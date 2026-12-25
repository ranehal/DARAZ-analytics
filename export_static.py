"""Export SQLite database to static JSON files for GitHub Pages hosting."""
import os, json
import db
from price_rules import summarise_rows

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
    products = db.get_products()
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
    with open("data/analytics.json", "w", encoding="utf-8") as f:
        json.dump(analytics, f, indent=2, ensure_ascii=False)

    # 6. Product Details
    with db.get_conn() as conn:
        all_p = conn.execute("SELECT * FROM products").fetchall()
        for p_row in all_p:
            product = dict(p_row)
            item_id = product["item_id"]
            history = db.get_price_history(item_id, days=180)
            p_stats = db.get_price_stats(item_id)
            unit_history = []
            if product["unit_qty"] and product["unit_qty"] > 0:
                for h in history:
                    unit_history.append({
                        "scraped_at": h["scraped_at"],
                        "unit_price": round(h["price"] / product["unit_qty"], 2),
                        "unit": product["unit"]
                    })
            detail = {
                "product": product,
                "history": history,
                "unit_history": unit_history,
                "stats": p_stats
            }
            with open(f"data/products/{item_id}.json", "w", encoding="utf-8") as f:
                json.dump(detail, f, indent=2)

    print("Static export completed successfully!")

if __name__ == "__main__":
    export()
