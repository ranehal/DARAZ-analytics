"""
Daraz Bangladesh price fetcher.

Reads the shop's own category pages (/smartphones/ and so on), a limited number per run, slowly and one at a time.
/catalog/ (the search box) is off limits in the shop's robots.txt, and filed items under the wrong category.
When the shop answers with its "prove you are human" page the run ends there; the next run goes on with the pages left.
Run:  python scraper.py [--pages N]
"""
import re, html, json, os, time, random, argparse, logging
from datetime import date
from urllib.parse import urljoin
import requests
import config
from db import (init_db, upsert_product, insert_price, get_all_categories, upsert_campaign, save_flash_sale,
                pages_by_age, mark_page, page_was_read)

# Discovery (Scrapling-powered) is optional — the core scraper must keep
# working even when Scrapling isn't installed (e.g. on Kaggle).
try:
    import discovery
    HAS_DISCOVERY = True
except Exception:
    discovery = None
    HAS_DISCOVERY = False

# ── Config ───────────────────────────────────────────────────────────────────
BASE       = "https://www.daraz.com.bd"
HEADERS    = {
    "User-Agent":      "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept":          "application/json, text/javascript, */*; q=0.01",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer":         BASE + "/",
    "X-Requested-With": "XMLHttpRequest",
}
SESSION  = requests.Session()
SESSION.headers.update(HEADERS)

logging.basicConfig(level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.FileHandler("scraper.log", encoding="utf-8"), logging.StreamHandler()])
log = logging.getLogger(__name__)

# ── Unit-price parser ────────────────────────────────────────────────────────
UNIT_RE = re.compile(
    r'(\d+\.?\d*)\s*'
    r'(kg|g|lb|oz|L|ml|litre|liter|pcs|pc|piece|pieces|pack|set|pair|pairs|m|cm|mm|roll|sheet|tablet|tab|capsule|cap|sachet|bottle|box|bag|tin|jar)\b',
    re.IGNORECASE
)
UNIT_CANON = {
    "litre":"L","liter":"L","pieces":"pcs","piece":"pcs","pc":"pcs",
    "pairs":"pair","capsule":"cap","tablet":"tab",
}

def parse_unit(name: str):
    m = UNIT_RE.search(name)
    if not m: return None, None
    qty  = float(m.group(1))
    unit = UNIT_CANON.get(m.group(2).lower(), m.group(2).lower())
    return unit, qty

class Refused(Exception):
    """The shop asks for proof of a human visitor, or tells us to slow down. Not to be worked around: stop."""


def read_category(slug):
    """(items, number of items the shop lists) of a category page, or (None, None) if there is no such page."""
    r = SESSION.get(f"{BASE}/{slug}/", params={"ajax": "true"}, timeout=25)
    if r.status_code in (403, 429) or "/punish" in r.text[:3000] or "x5secdata" in r.text[:3000]:
        raise Refused(f"HTTP {r.status_code} on /{slug}/")
    r.raise_for_status()
    try:
        data = r.json()
    except ValueError:
        return None, None  # an ordinary web page: this address is not a category
    total = (data.get("mainInfo") or {}).get("totalResults")
    return _extract_items_from_api(data), int(total or 0)


def scrape_categories(max_pages):
    """Read the category pages that waited longest. Returns (pages read, items saved)."""
    ids = {c["slug"]: c["id"] for c in get_all_categories()}
    ours = {page: ids[cat] for cat, pages in config.CATEGORY_PAGES.items() if cat in ids for page in pages}
    read = saved = failed = 0
    for slug in pages_by_age(ours)[:max_pages]:
        if read or failed:
            time.sleep(random.uniform(*config.PAUSE))
        try:
            items, total = read_category(slug)
        except Refused as exc:
            log.warning("Daraz wants no more visits for now (%s). Stopping after %d pages.", exc, read)
            break
        except requests.RequestException as exc:
            failed += 1
            log.warning("/%s/ failed: %s", slug, exc)
            if failed >= 5:
                log.warning("Five pages failed, stopping.")
                break
            continue
        read += 1
        mark_page(slug, total)
        if items is None:
            log.warning("/%s/ is not a category page any more", slug)
            continue
        n = _save_products(items, ours[slug])
        saved += n
        log.info("  %-40s %3d saved, the shop lists %s", slug, n, f"{total:,}")
    return read, saved

def _extract_items_from_api(data: dict):
    if not isinstance(data, dict): return []
    
    mods = data.get("mods") or data.get("mainInfo", {}).get("mods") or {}
    items = mods.get("listItems") or []
    if items: return items
    
    items = data.get("listItems") or data.get("items") or []
    if items: return items

    nested = data.get("data") or {}
    items  = nested.get("items") or nested.get("products") or []
    if items: return items

    return []

def _extract_price(item):
    price_raw = (item.get("price") or item.get("rrp_price") or
                 item.get("sale_price") or item.get("salePrice") or "0")
    orig_raw  = (item.get("original_price") or item.get("originalPrice") or item.get("originalPriceShow"))
    try: price = float(re.sub(r"[^\d.]", "", str(price_raw)))
    except: price = 0.0
    try: orig  = float(re.sub(r"[^\d.]", "", str(orig_raw)))
    except: orig = None
    discount = item.get("discount") or item.get("priceDiscount")
    try: discount = float(re.sub(r"[^\d.]", "", str(discount))) if discount else None
    except: discount = None
    return price, orig, discount

def _sold(item):
    """'341 sold' -> 341, '1.2K sold' -> 1200"""
    m = re.match(r"\s*([\d.,]+)\s*([KkMm]?)", str(item.get("itemSoldCntShow") or item.get("sold") or item.get("soldCount") or ""))
    try: return int(float(m.group(1).replace(",", "")) * {"k": 1e3, "m": 1e6}.get(m.group(2).lower(), 1)) if m else None
    except ValueError: return None

OFFERS = {"FreeshippingAndVoucherMax": ("Free delivery", "Voucher"), "voucherMax": ("Voucher",), "lazMall": ("DarazMall",),
          "coins": ("Coins",), "lowestPrice": ("Best price",), "choice": ("Choice",), "campaign": ("Campaign",)}

def _offers(item):
    """The badges the shop puts on an item, in plain words: 'Free delivery,Voucher'"""
    found = [o for i in item.get("icons") or [] for o in OFFERS.get(i.get("bizType"), ())]
    return ",".join(dict.fromkeys(found)) or None

def _save_products(items, cat_id: int, at=None):
    saved = 0
    for item in items:
        try:
            item_id = str(item.get("itemId") or item.get("id") or item.get("skuId") or "")
            name    = html.unescape(item.get("name") or item.get("title") or "").strip()
            if not item_id or not name: continue

            brand   = html.unescape(item.get("brandName") or item.get("brand") or item.get("sellerName") or "") or None
            url     = item.get("itemUrl") or item.get("url") or ""
            if url and not url.startswith("http"): url = urljoin("https:", url) if url.startswith("//") else urljoin(BASE, url)
            url     = url.split("?")[0]  # the rest is tracking, in the app even the visitor's IP address
            image   = (item.get("image") or item.get("mainImage") or item.get("thumbnailUrl") or "")

            unit, unit_qty = parse_unit(name)

            rating     = item.get("ratingScore") or item.get("averageRating")
            review_cnt = item.get("review") or item.get("reviewCount")
            sold_cnt   = _sold(item)

            try: rating     = float(rating) if rating else None
            except: rating = None
            try: review_cnt = int(review_cnt) if review_cnt else None
            except: review_cnt = None

            price, orig, discount = _extract_price(item)
            if price <= 0: continue

            prod_id = upsert_product(item_id, name, brand=brand, category_id=cat_id,
                                     url=url, image=image, unit=unit, unit_qty=unit_qty, offers=_offers(item))
            insert_price(prod_id, price, original=orig, discount=discount,
                         rating=rating, review_cnt=review_cnt, sold_cnt=sold_cnt,
                         in_stock=0 if item.get("inStock") is False else 1, at=at)
            saved += 1
        except Exception as exc:
            log.warning("Failed saving item %s: %s", item.get("itemId","?"), exc)
    return saved

def import_app_feed(path=os.path.join(config.DATA_DIR, "app_feed.json")):
    """Items seen while browsing the Daraz app on a phone (launch/dz_feed.py): {"seen_at", "items": {our category: [...]}, "flash": [...]}.
    Read once."""
    if not os.path.exists(path):
        return 0
    with open(path, encoding="utf-8") as f:
        feed = json.load(f)
    name = "app " + feed["seen_at"]
    if page_was_read(name):
        return 0
    ids = {c["slug"]: c["id"] for c in get_all_categories()}
    n = sum(_save_products(items, ids[slug], at=feed["seen_at"]) for slug, items in feed["items"].items() if slug in ids)
    for f in feed.get("flash", []):
        save_flash_sale(**f, at=feed["seen_at"])
    mark_page(name, n)
    log.info("App feed of %s: %d items", feed["seen_at"], n)
    return n

# ── Main ──────────────────────────────────────────────────────────────────────

def run(max_pages: int = config.PAGES_PER_RUN):
    init_db()
    log.info("=== Daraz price fetcher starting — %s ===", date.today())

    # ── Section discovery via Scrapling (flash sales, fests, campaigns) ──
    if HAS_DISCOVERY:
        try:
            discovered = discovery.discover()
            for camp in discovered.get("campaigns", []):
                upsert_campaign(camp["slug"], camp["name"], section=camp.get("section", "campaign"),
                                badge=camp.get("badge"), url=camp.get("url"))
            for fs in discovered.get("flash_sales", []):
                save_flash_sale(fs["item_id"], name=fs.get("name"), image=fs.get("image"),
                                url=fs.get("url"), price=fs.get("price"),
                                original=fs.get("original"), discount=fs.get("discount"),
                                sold=fs.get("sold"))
            log.info("Discovery complete: %d campaigns, %d flash-sale items, %d category cards.",
                     len(discovered.get("campaigns", [])),
                     len(discovered.get("flash_sales", [])),
                     len(discovered.get("categories", [])))
        except Exception as exc:
            log.warning("Discovery failed (non-fatal): %s", exc)
    else:
        log.info("Scrapling discovery unavailable — skipping flash-sale/campaign harvest.")

    import_app_feed()
    read, saved = scrape_categories(max_pages)
    log.info("=== Done: %d category pages read, %d items saved ===", read, saved)
    _auto_export()


def _auto_export():
    """Auto-export static JSON for GitHub Pages hosting."""
    try:
        from export_static import export as export_static_json
        log.info("Exporting static data for GitHub Pages...")
        export_static_json()
    except Exception as exc:
        log.warning("Failed to auto-export static data: %s", exc)

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Daraz price fetcher")
    ap.add_argument("--pages", type=int, default=config.PAGES_PER_RUN, help="category pages to read (default: %(default)s)")
    args = ap.parse_args()
    run(max_pages=args.pages)
