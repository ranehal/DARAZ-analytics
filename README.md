# Daraz Analytics — E-Commerce Price History & Market Intelligence

Comprehensive price trend tracking, discount analyzer, flash-sale monitor, and
campaign/fest tracker for Daraz Bangladesh.

---

<!-- launch -->
## 🎬 Launch film

<p align="center">
  <a href="https://ranehal.github.io/DARAZ-analytics/launch.mp4"><img src=".github/media/launch.gif" width="100%" alt="DarazPulse launch film, silent preview. Select it to open the full film with sound."></a>
</p>

<p align="center">
  <b><a href="https://ranehal.github.io/DARAZ-analytics/">Open the live dashboard</a></b> ·
  <a href="https://ranehal.github.io/DARAZ-analytics/launch.mp4">Watch the full film with sound</a> (1080p, 20 s) ·
  <a href=".github/media/SPEC.md">Read the film spec</a>
</p>

A split-flap departures board. The camera never moves; everything on screen is a flap, photos included.

## 🌐 The dashboard

<table>
  <tr>
    <td width="76%"><a href="https://ranehal.github.io/DARAZ-analytics/"><img src=".github/media/launch-desktop.jpg" alt="DarazPulse on a desktop screen"></a></td>
    <td width="24%"><a href="https://ranehal.github.io/DARAZ-analytics/"><img src=".github/media/launch-phone.jpg" alt="DarazPulse on a phone"></a></td>
  </tr>
</table>

A dark departures board with orange for today's price. It adapts to desktop, tablet and phone.

In the data behind the film (4 June 2026 to 26 December 2026): **27,862** products, **6,752** with a price that moved, **772** at a real low. A price counts as a low only if it has been at least 3% and ৳1 higher before.

---

## ✨ What's Inside

A **multi-section intelligence dashboard** (`templates/index.html`, also served
statically as `index.html` for GitHub Pages):

- **Overview** — live flash sales, active fests/campaigns, and biggest price drops.
- **Flash Sales** — items harvested straight from the Daraz homepage SSR payload.
- **Fests & Campaigns** — every active sale/fest/voucher section (11.11, Eid, Mall Fest…).
- **Deals & Drops** — biggest price drops, top discounts, best sellers, 7-day movers.
- **Analytics** — category distribution & discount-distribution charts (Chart.js).
- **All Products** — search, sort (price/discount/rating), all-time-low filter, CSV export.

## 🛠️ Architecture

| Layer | File | Purpose |
|-------|------|---------|
| **Discovery** | `discovery.py` | Scrapling-powered harvesting of categories, flash sales & campaign sections |
| **Scraper** | `scraper.py` | Uncapped category product scraping (live API, threaded) |
| **DB** | `db.py` | SQLite store: products, price_history, campaigns, flash_sales + analytics queries |
| **API** | `app.py` | Flask REST API + CSV export |
| **Static** | `export_static.py` | Emits JSON for GitHub Pages hosting |
| **Config** | `config.py` | Central constants & known-campaign registry |

### Discovery via Scrapling
`discovery.py` uses [Scrapling](https://github.com/D4Vinci/Scrapling) with stealthy
TLS impersonation to harvest the Daraz homepage SSR payload, extracting:
- **Flash-sale cards** (price, original, discount %, sold count, clean URL)
- **Campaign / fest / voucher links** (classified by slug)
- **Category chips** (real category IDs & names)

It **gracefully falls back to plain `requests`** when Scrapling isn't installed, so
the Kaggle orchestrator (which clones this repo and runs `scraper.py`) never breaks.

## ⚡ Run

```bash
pip install -r requirements.txt

# Full scrape (categories + discovery + products + export)
python scraper.py --pages 100

# Refresh categories & discovery only
python scraper.py --categories-only

# Serve the Flask dashboard
python app.py           # → http://localhost:5000

# Or serve the static export
python export_static.py
python -m http.server 8000
```

## 🗄️ Database

SQLite (`daraz_prices.db`) with WAL mode. Tables: `categories`, `products`,
`price_history`, `campaigns`, `flash_sales`. Analytics helpers include price drops,
top discounts, best sellers, price movers, category/discount distributions.
