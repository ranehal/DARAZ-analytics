"""Export SQLite database to static JSON files for GitHub Pages hosting."""
import os, json
from datetime import datetime, timedelta, timezone
from itertools import groupby
import db
from price_rules import summarise_rows

def is_sample(p):
    """seed.py's example products have made-up prices; they never belong on the site."""
    return str(p["item_id"]).startswith("DRZ-")

def write_product(product, rows):
    """data/products/<item>.json: the last price of every day in the last 180 days, and all-time figures."""
    since = (datetime.now(timezone.utc) - timedelta(days=180)).strftime("%Y-%m-%d %H:%M:%S")
    days = {}
    for r in rows:
        r.pop("product_id")
        if r["scraped_at"] >= since:
            days[r["scraped_at"][:10]] = r
    history, prices, qty = list(days.values()), [r["price"] for r in rows], product["unit_qty"]
    detail = {
        "product": product,
        "history": history,
        "unit_history": [{"scraped_at": h["scraped_at"], "unit_price": round(h["price"] / qty, 2), "unit": product["unit"]}
                         for h in history] if qty and qty > 0 else [],
        "stats": {"min_price": min(prices), "max_price": max(prices), "avg_price": sum(prices) / len(prices),
                  "data_points": len(rows), "first_seen": rows[0]["scraped_at"], "last_seen": rows[-1]["scraped_at"]},
    }
    with open(f"data/products/{product['item_id']}.json", "w", encoding="utf-8") as f:
        json.dump(detail, f, indent=2)

def export():
    db.init_db()
    os.makedirs("data", exist_ok=True)
    os.makedirs("data/products", exist_ok=True)

    # 1. Stats
    stats = db.get_dashboard_stats()
    with open("data/stats.json", "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2)

    # 2. Categories
    all_cats = db.get_all_categories()
    cat_map = {c["id"]: {**c, "children": []} for c in all_cats}
    tree = []
    for c in all_cats:
        if c["parent_id"] and c["parent_id"] in cat_map:
            cat_map[c["parent_id"]]["children"].append(cat_map[c["id"]])
        elif not c["parent_id"]:
            tree.append(cat_map[c["id"]])
    with open("data/categories.json", "w", encoding="utf-8") as f:
        json.dump(tree, f, indent=2)

    # 3. Products
    products = [p for p in db.get_products() if not is_sample(p)]
    with db.get_conn() as conn:
        summary = summarise_rows(tuple(r) for r in conn.execute(
            "SELECT product_id, scraped_at, price FROM price_history ORDER BY product_id, scraped_at"))
    for p in products:
        p.update(summary.get(p["id"], {}))
    for p in products:
        p["unit_price"] = None
        p["unit_str"] = None
        if p["price"] and p["unit_qty"] and p["unit"]:
            u_price = p["price"] / p["unit_qty"]
            p["unit_price"] = round(u_price, 2)
            p["unit_str"] = f"৳{round(u_price, 2)} / {p['unit']}"

    with open("data/products.json", "w", encoding="utf-8") as f:
        json.dump(products, f, separators=(",", ":"))

    # 4. Campaigns & Flash Sales
    with open("data/campaigns.json", "w", encoding="utf-8") as f:
        json.dump(db.get_campaigns(), f, indent=2, ensure_ascii=False)
    with open("data/flash_sales.json", "w", encoding="utf-8") as f:
        json.dump(db.get_flash_sales(), f, indent=2, ensure_ascii=False)

    # 5. Analytics payloads
    analytics = {
        "price_drops": db.get_price_drops(),
        "top_discounts": db.get_top_discounts(),
        "top_sellers": db.get_top_sellers(),
        "category_distribution": db.get_category_distribution(),
        "discount_distribution": db.get_discount_distribution(),
        "price_movers": db.get_price_change_leaders(),
    }
    analytics = {k: [p for p in v if not is_sample(p)] if v and isinstance(v, list) and "item_id" in v[0] else v
                 for k, v in analytics.items()}
    with open("data/analytics.json", "w", encoding="utf-8") as f:
        json.dump(analytics, f, indent=2, ensure_ascii=False)

    # 6. Product Details: all prices read once, in order, instead of three queries per product
    with db.get_conn() as conn:
        everyone = {r["id"]: dict(r) for r in conn.execute("SELECT * FROM products")}
        rows = conn.execute("""
            SELECT product_id, price, original, discount, rating, review_cnt, sold_cnt, in_stock, scraped_at
            FROM price_history ORDER BY product_id, scraped_at, id""")
        for pid, group in groupby(rows, key=lambda r: r["product_id"]):
            product = everyone.get(pid)
            if product and not is_sample(product):
                write_product(product, [dict(r) for r in group])

    print("Static export completed successfully!")

if __name__ == "__main__":
    export()
