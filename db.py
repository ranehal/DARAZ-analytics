"""Database layer — SQLite price history store (CamelCamelCamel style)."""
import sqlite3, contextlib, os

from price_rules import low_sql

DB_PATH = os.path.join(os.path.dirname(__file__), "daraz_prices.db")

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS categories (
    id        INTEGER PRIMARY KEY,
    slug      TEXT UNIQUE NOT NULL,
    name      TEXT NOT NULL,
    parent_id INTEGER REFERENCES categories(id),
    url       TEXT,
    level     INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS products (
    id           INTEGER PRIMARY KEY,
    item_id      TEXT UNIQUE NOT NULL,
    name         TEXT NOT NULL,
    brand        TEXT,
    category_id  INTEGER REFERENCES categories(id),
    url          TEXT,
    image        TEXT,
    unit         TEXT,        -- kg / L / pcs / g / ml etc.
    unit_qty     REAL,        -- numeric quantity for unit price calc
    created_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at   DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS price_history (
    id          INTEGER PRIMARY KEY,
    product_id  INTEGER NOT NULL REFERENCES products(id),
    price       REAL NOT NULL,
    original    REAL,
    discount    REAL,
    rating      REAL,
    review_cnt  INTEGER,
    sold_cnt    INTEGER,
    in_stock    INTEGER DEFAULT 1,
    scraped_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_ph_product  ON price_history(product_id);
CREATE INDEX IF NOT EXISTS idx_ph_scraped  ON price_history(scraped_at);
CREATE INDEX IF NOT EXISTS idx_prod_cat    ON products(category_id);
CREATE INDEX IF NOT EXISTS idx_cat_parent  ON categories(parent_id);

CREATE TABLE IF NOT EXISTS campaigns (
    id          INTEGER PRIMARY KEY,
    slug        TEXT UNIQUE NOT NULL,
    name        TEXT NOT NULL,
    section     TEXT NOT NULL DEFAULT 'campaign',
    badge       TEXT,
    url         TEXT,
    first_seen  DATETIME DEFAULT CURRENT_TIMESTAMP,
    last_seen   DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS flash_sales (
    id          INTEGER PRIMARY KEY,
    item_id     TEXT NOT NULL,
    name        TEXT,
    image       TEXT,
    url         TEXT,
    price       REAL,
    original    REAL,
    discount    REAL,
    sold        INTEGER,
    scraped_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_fs_item   ON flash_sales(item_id);
CREATE INDEX IF NOT EXISTS idx_fs_scrape ON flash_sales(scraped_at);

CREATE TABLE IF NOT EXISTS category_pages (
    slug     TEXT PRIMARY KEY,
    listed   INTEGER,
    read_at  DATETIME
);
"""

@contextlib.contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def init_db():
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        if "offers" not in [r["name"] for r in conn.execute("PRAGMA table_info(products)")]:
            conn.execute("ALTER TABLE products ADD COLUMN offers TEXT")

# ── Categories ────────────────────────────────────────────────────────────────

def upsert_category(slug, name, parent_id=None, url=None, level=0):
    with get_conn() as conn:
        conn.execute("""
            INSERT INTO categories(slug,name,parent_id,url,level)
            VALUES(?,?,?,?,?)
            ON CONFLICT(slug) DO UPDATE SET
                name=excluded.name, parent_id=excluded.parent_id,
                url=excluded.url,  level=excluded.level
        """, (slug, name, parent_id, url, level))
        return conn.execute("SELECT id FROM categories WHERE slug=?", (slug,)).fetchone()[0]

def get_all_categories():
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT c.*, COUNT(p.id) as item_count
            FROM categories c
            LEFT JOIN products p ON p.category_id = c.id
            GROUP BY c.id
            ORDER BY c.level, c.name
        """).fetchall()
        return [dict(r) for r in rows]

# ── Products ─────────────────────────────────────────────────────────────────

def upsert_product(item_id, name, brand=None, category_id=None, url=None, image=None, unit=None, unit_qty=None, offers=None):
    with get_conn() as conn:
        conn.execute("""
            INSERT INTO products(item_id,name,brand,category_id,url,image,unit,unit_qty,offers)
            VALUES(?,?,?,?,?,?,?,?,?)
            ON CONFLICT(item_id) DO UPDATE SET
                name=excluded.name, brand=excluded.brand,
                category_id=excluded.category_id, url=excluded.url,
                image=excluded.image, unit=excluded.unit,
                unit_qty=excluded.unit_qty, offers=excluded.offers, updated_at=CURRENT_TIMESTAMP
        """, (item_id, name, brand, category_id, url, image, unit, unit_qty, offers))
        return conn.execute("SELECT id FROM products WHERE item_id=?", (item_id,)).fetchone()[0]

def get_products(category_id=None, limit=0, offset=0, search=None, alltime_low=False):
    with get_conn() as conn:
        wheres, params = [], []
        if category_id:
            wheres.append("p.category_id=?"); params.append(category_id)
        if search:
            wheres.append("p.name LIKE ?"); params.append(f"%{search}%")
            
        where_sql = ("WHERE " + " AND ".join(wheres)) if wheres else ""
        
        sql = f"""
            SELECT p.*,
                   ph.price, ph.original, ph.discount, ph.rating, ph.review_cnt, ph.sold_cnt,
                   ph.in_stock, ph.scraped_at,
                   c.name AS category_name, c.slug AS category_slug,
                   stats.min_price, stats.max_price, stats.avg_price
            FROM products p
            LEFT JOIN (
                SELECT product_id, price, original, discount, rating, review_cnt,
                       sold_cnt, in_stock, scraped_at
                FROM (SELECT *, MAX(id) FROM price_history GROUP BY product_id)
            ) ph ON ph.product_id = p.id
            LEFT JOIN (
                SELECT product_id, MIN(price) as min_price, MAX(price) as max_price, AVG(price) as avg_price
                FROM price_history
                GROUP BY product_id
            ) stats ON stats.product_id = p.id
            LEFT JOIN categories c ON c.id = p.category_id
            {where_sql}
        """
        
        if alltime_low:
            sql += (" AND " if where_sql else " WHERE ") + low_sql("ph.price", "stats.min_price", "stats.max_price")

        sql += " ORDER BY ph.scraped_at DESC "
        if limit and limit > 0:
            sql += " LIMIT ? OFFSET ? "
            params.extend([limit, offset])

        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

# ── Price History ─────────────────────────────────────────────────────────────

def insert_price(product_id, price, original=None, discount=None, rating=None,
                 review_cnt=None, sold_cnt=None, in_stock=1, at=None):
    """Store a price. While it stays the same only its last day moves on: one row for the first day, one for the latest.

    at: when the price was seen (UTC), if not now. Prices older than the newest one we have are left out.
    GitHub refuses files over 100 MB, and three quarters of the old rows repeated the price before them.
    """
    with get_conn() as conn:
        last = conn.execute("SELECT id, price, original, scraped_at FROM price_history WHERE product_id=? "
                            "ORDER BY scraped_at DESC, id DESC LIMIT 2", (product_id,)).fetchall()
        if at and last and last[0]["scraped_at"] >= at:
            return
        if len(last) == 2 and all(r["price"] == price and r["original"] == original for r in last):
            conn.execute("UPDATE price_history SET discount=?, rating=?, review_cnt=?, sold_cnt=?, in_stock=?, "
                         "scraped_at=COALESCE(?,CURRENT_TIMESTAMP) WHERE id=?",
                         (discount, rating, review_cnt, sold_cnt, in_stock, at, last[0]["id"]))
            return
        conn.execute("""
            INSERT INTO price_history(product_id,price,original,discount,rating,review_cnt,sold_cnt,in_stock,scraped_at)
            VALUES(?,?,?,?,?,?,?,?,COALESCE(?,CURRENT_TIMESTAMP))
        """, (product_id, price, original, discount, rating, review_cnt, sold_cnt, in_stock, at))

# ── Which category page was read when ─────────────────────────────────────────

def pages_by_age(slugs):
    """The given category pages, never read first, then the longest ago."""
    with get_conn() as conn:
        seen = dict(conn.execute("SELECT slug, read_at FROM category_pages").fetchall())
    return sorted(slugs, key=lambda s: seen.get(s) or "")

def page_was_read(slug):
    with get_conn() as conn:
        return conn.execute("SELECT 1 FROM category_pages WHERE slug=?", (slug,)).fetchone() is not None

def mark_page(slug, listed=None):
    """Remember that a page was read and how many items the shop lists there (None: the page does not exist)."""
    with get_conn() as conn:
        conn.execute("INSERT INTO category_pages(slug,listed,read_at) VALUES(?,?,CURRENT_TIMESTAMP) "
                     "ON CONFLICT(slug) DO UPDATE SET listed=excluded.listed, read_at=excluded.read_at", (slug, listed))

def get_price_history(item_id, days=180):
    with get_conn() as conn:
        row = conn.execute("SELECT id FROM products WHERE item_id=?", (item_id,)).fetchone()
        if not row: return []
        rows = conn.execute("""
            SELECT price, original, discount, rating, review_cnt, sold_cnt, in_stock, scraped_at
            FROM price_history
            WHERE id IN (
                SELECT MAX(id) FROM price_history
                WHERE product_id=? AND scraped_at >= datetime('now', ?)
                GROUP BY date(scraped_at)
            )
            ORDER BY scraped_at ASC
        """, (row[0], f"-{days} days")).fetchall()
        return [dict(r) for r in rows]

def get_price_stats(item_id):
    with get_conn() as conn:
        row = conn.execute("SELECT id FROM products WHERE item_id=?", (item_id,)).fetchone()
        if not row: return {}
        stats = conn.execute("""
            SELECT MIN(price) min_price, MAX(price) max_price, AVG(price) avg_price,
                   COUNT(*) data_points,
                   MIN(scraped_at) first_seen, MAX(scraped_at) last_seen
            FROM price_history WHERE product_id=?
        """, (row[0],)).fetchone()
        return dict(stats) if stats else {}

# ── Dashboard Stats ───────────────────────────────────────────────────────────

def get_dashboard_stats():
    with get_conn() as conn:
        alltime_low_cnt = conn.execute(f"""
            SELECT COUNT(DISTINCT p.id)
            FROM products p
            JOIN (
                SELECT product_id, price FROM (SELECT *, MAX(id) FROM price_history GROUP BY product_id)
            ) ph ON ph.product_id = p.id
            JOIN (
                SELECT product_id, MIN(price) as min_price, MAX(price) as max_price FROM price_history GROUP BY product_id
            ) stats ON stats.product_id = p.id
            WHERE {low_sql("ph.price", "stats.min_price", "stats.max_price")}
        """).fetchone()[0]

        return {
            "total_products":   conn.execute("SELECT COUNT(*) FROM products").fetchone()[0],
            "total_categories": conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0],
            "total_records":    conn.execute("SELECT COUNT(*) FROM price_history").fetchone()[0],
            "alltime_low_cnt":  alltime_low_cnt,
            "last_scrape":      conn.execute("SELECT MAX(scraped_at) FROM price_history").fetchone()[0],
            "flash_sale_cnt":   conn.execute("SELECT COUNT(DISTINCT item_id) FROM flash_sales").fetchone()[0],
            "campaign_cnt":     conn.execute("SELECT COUNT(*) FROM campaigns").fetchone()[0],
        }

# ── Campaigns ─────────────────────────────────────────────────────────────────

def upsert_campaign(slug, name, section="campaign", badge=None, url=None):
    with get_conn() as conn:
        conn.execute("""
            INSERT INTO campaigns(slug,name,section,badge,url,first_seen,last_seen)
            VALUES(?,?,?,?,?,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)
            ON CONFLICT(slug) DO UPDATE SET
                name=excluded.name, section=excluded.section,
                badge=excluded.badge, url=excluded.url, last_seen=CURRENT_TIMESTAMP
        """, (slug, name, section, badge, url))
        return conn.execute("SELECT id FROM campaigns WHERE slug=?", (slug,)).fetchone()[0]

def get_campaigns(section=None):
    with get_conn() as conn:
        sql = "SELECT * FROM campaigns"
        params = []
        if section:
            sql += " WHERE section=?"
            params.append(section)
        sql += " ORDER BY section, name"
        return [dict(r) for r in conn.execute(sql, params).fetchall()]

# ── Flash Sales ───────────────────────────────────────────────────────────────

def save_flash_sale(item_id, name=None, image=None, url=None,
                    price=None, original=None, discount=None, sold=None, at=None):
    with get_conn() as conn:
        conn.execute("""
            INSERT INTO flash_sales(item_id,name,image,url,price,original,discount,sold,scraped_at)
            VALUES(?,?,?,?,?,?,?,?,COALESCE(?,CURRENT_TIMESTAMP))
        """, (item_id, name, image, url, price, original, discount, sold, at))

def get_flash_sales(limit=100):
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT * FROM flash_sales
            WHERE id IN (SELECT MAX(id) FROM flash_sales GROUP BY item_id)
            ORDER BY scraped_at DESC, discount DESC
            LIMIT ?
        """, (limit,)).fetchall()
        return [dict(r) for r in rows]

# ── Analytics ─────────────────────────────────────────────────────────────────

def get_price_drops(limit=50, min_pct=1.0):
    """Products whose current price is below their recent peak — biggest drops."""
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT p.item_id, p.name, p.brand, p.image, p.unit, p.unit_qty,
                   c.name AS category_name,
                   cur.price AS current_price,
                   stats.min_price, stats.max_price,
                   ROUND((stats.max_price - cur.price) / stats.max_price * 100.0, 1) AS drop_pct
            FROM products p
            JOIN (
                SELECT product_id, price FROM (SELECT *, MAX(id) FROM price_history GROUP BY product_id)
            ) cur ON cur.product_id = p.id
            JOIN (
                SELECT product_id, MIN(price) AS min_price, MAX(price) AS max_price
                FROM price_history GROUP BY product_id
            ) stats ON stats.product_id = p.id
            LEFT JOIN categories c ON c.id = p.category_id
            WHERE stats.max_price > 0
              AND (stats.max_price - cur.price) / stats.max_price * 100.0 >= ?
            ORDER BY drop_pct DESC
            LIMIT ?
        """, (min_pct, limit)).fetchall()
        return [dict(r) for r in rows]

def get_top_discounts(limit=50):
    """Products currently carrying the largest active discount."""
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT p.item_id, p.name, p.brand, p.image,
                   c.name AS category_name,
                   ph.price, ph.original, ph.discount
            FROM products p
            JOIN (
                SELECT product_id, price, original, discount FROM (SELECT *, MAX(id) FROM price_history GROUP BY product_id)
            ) ph ON ph.product_id = p.id
            LEFT JOIN categories c ON c.id = p.category_id
            WHERE ph.discount IS NOT NULL AND ph.discount > 0
            ORDER BY ph.discount DESC
            LIMIT ?
        """, (limit,)).fetchall()
        return [dict(r) for r in rows]

def get_top_sellers(limit=50):
    """Most-sold products in the catalog."""
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT p.item_id, p.name, p.brand, p.image,
                   c.name AS category_name,
                   ph.price, ph.rating, ph.review_cnt, ph.sold_cnt
            FROM products p
            JOIN (
                SELECT product_id, price, rating, review_cnt, sold_cnt FROM (SELECT *, MAX(id) FROM price_history GROUP BY product_id)
            ) ph ON ph.product_id = p.id
            LEFT JOIN categories c ON c.id = p.category_id
            WHERE ph.sold_cnt IS NOT NULL
            ORDER BY ph.sold_cnt DESC
            LIMIT ?
        """, (limit,)).fetchall()
        return [dict(r) for r in rows]

def get_category_distribution():
    """Product count per category for dashboard charts."""
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT c.name, COUNT(p.id) AS cnt
            FROM categories c
            LEFT JOIN products p ON p.category_id = c.id
            GROUP BY c.id
            HAVING cnt > 0
            ORDER BY cnt DESC
        """).fetchall()
        return [dict(r) for r in rows]

def get_discount_distribution():
    """Histogram of active discounts for charts."""
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT
                SUM(CASE WHEN discount < 10 THEN 1 ELSE 0 END) AS d0_10,
                SUM(CASE WHEN discount >= 10 AND discount < 25 THEN 1 ELSE 0 END) AS d10_25,
                SUM(CASE WHEN discount >= 25 AND discount < 50 THEN 1 ELSE 0 END) AS d25_50,
                SUM(CASE WHEN discount >= 50 AND discount < 75 THEN 1 ELSE 0 END) AS d50_75,
                SUM(CASE WHEN discount >= 75 THEN 1 ELSE 0 END) AS d75_100
            FROM (SELECT *, MAX(id) FROM price_history GROUP BY product_id)
              WHERE discount IS NOT NULL
        """).fetchone()
        return dict(rows) if rows else {}

def get_price_change_leaders(days=7, limit=50):
    """Price movers over the last N days (absolute change, up or down)."""
    with get_conn() as conn:
        rows = conn.execute("""
            WITH latest AS (
                SELECT product_id, price, scraped_at FROM (SELECT *, MAX(id) FROM price_history GROUP BY product_id)
            ),
            earliest AS (
                SELECT product_id, price FROM (SELECT *, MIN(id) FROM price_history WHERE scraped_at <= datetime('now', ?) GROUP BY product_id)
            )
            SELECT p.item_id, p.name, p.brand, p.image, c.name AS category_name,
                   l.price AS current_price, e.price AS old_price,
                   ROUND((l.price - e.price) / e.price * 100.0, 1) AS change_pct
            FROM products p
            JOIN latest l ON l.product_id = p.id
            JOIN earliest e ON e.product_id = p.id
            LEFT JOIN categories c ON c.id = p.category_id
            WHERE e.price > 0
            ORDER BY change_pct DESC
            LIMIT ?
        """, (f"-{days} days", limit)).fetchall()
        return [dict(r) for r in rows]

if __name__ == "__main__":
    init_db()
    print("Database initialised:", DB_PATH)
