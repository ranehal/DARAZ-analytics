"""Central configuration for the Daraz Analytics stack."""
import os

BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
BASE_URL   = "https://www.daraz.com.bd"
DB_PATH    = os.path.join(BASE_DIR, "daraz_prices.db")
DATA_DIR   = os.path.join(BASE_DIR, "data")
PRODUCTS_DIR = os.path.join(DATA_DIR, "products")

CURRENCY   = "৳"

# Scrapling fetcher defaults (stealthy, chrome TLS impersonation)
IMPERSONATE = "chrome"
REQUEST_TIMEOUT = 30
MAX_RETRIES = 3

# Known campaign / fest / flash-sale sections to surface on the dashboard.
# Slug -> (human label, section type)
KNOWN_CAMPAIGNS = {
    "flash-sale":         ("Flash Sale",        "flash_sale"),
    "collectible-vouchers": ("Voucher Center",  "voucher"),
    "eid-big-sale":       ("Eid Big Sale",      "fest"),
    "grand-eid-fest":     ("Grand Eid Fest",    "fest"),
    "bn-grand-eid-fest":  ("Eid Fest (BN)",     "fest"),
    "daraz-mall-fest":    ("Daraz Mall Fest",   "fest"),
    "10-10-mega-sale":    ("10.10 Mega Sale",   "fest"),
    "11-11-sale-gcp":     ("11.11 Sale",        "fest"),
    "11-11-sale":         ("11.11 Sale",        "fest"),
    "12-12-sale":         ("12.12 Sale",        "fest"),
    "valentines-day-sale":("Valentine's Day",   "fest"),
    "anniversary-sale":   ("Anniversary Sale",  "fest"),
    "bn-11-11-sale":      ("11.11 (BN)",        "fest"),
    "bn-valentines-day-sale": ("Valentine's (BN)", "fest"),
}

# Section emoji / badges used for UI polish
SECTION_BADGE = {
    "flash_sale": "⚡",
    "voucher":    "🎟️",
    "fest":       "🎉",
    "campaign":   "📣",
}

# Our category -> the shop's own category pages (names from its sitemap). Read in rotation, a few every night.
CATEGORY_PAGES = {
    "rice-grain":          ["rice", "groceries-canned-dry-packaged-food-noodles-pasta-rice"],
    "edible-oil":          ["cooking-oil", "rice-bran-oil"],
    "beverages":           ["tea", "coffee", "groceries-beverages-juices", "groceries-beverages-soft-drinks"],
    "groceries":           ["snacks", "dairy-milk", "groceries-dairy-chilled-cooking-ingredients", "snack-cookies"],
    "smartphones":         ["smartphones"],
    "laptops":             ["laptops", "gaming-laptops", "macbooks"],
    "audio":               ["wireless-earbuds", "headphones-headsets", "portable-speakers"],
    "electronics":         ["mobile-power-banks", "smart-watches", "fitness-trackers"],
    "skincare":            ["face-moisturizer", "dermacare-sunscreen-aftersun", "men-skin-care"],
    "haircare":            ["hair-shampoo", "hair-oils", "hair-conditioner"],
    "health-beauty":       ["womens-lipstick", "face-makeup", "multivitamin-supplements"],
    "kitchen-appliances":  ["blenders", "rice-cookers"],
    "air-cooling":         ["fans", "ceiling-fan", "air-conditioners"],
    "home-appliances":     ["cookware", "cookware-sets"],
    "mobiles-tablets":     ["tablets", "phone-tablet-chargers"],
    "computers":           ["computer-monitors", "basic-keyboards", "desktop-computer"],
    "tv-home-appliances":  ["televisions", "refrigerators", "washing-machine"],
    "cameras":             ["cctv-cameras", "video-camera", "camera-lenses"],
    "mens-fashion":        ["mens-t-shirts", "mens-shirts", "mens-jeans", "mens-shoes", "mens-watches"],
    "womens-fashion":      ["womens-sarees", "womens-kurtis", "womens-shoes", "womens-bags"],
    "kids-fashion":        ["boys-t-shirts", "boys-shoes", "girls-shoes"],
    "baby-toys":           ["baby-diapers", "stem-toys", "electronic-toys", "milk-formula"],
    "sports-outdoor":      ["cricket-bats", "footballs", "exercise-fitness", "travel-bags"],
    "home-living":         ["bedding", "furniture", "led-lighting"],
    "automotive":          ["motorcycle-helmets", "motorcycle-oils-fluids-sprays", "car-lights"],
    "books-stationery":    ["books-ebooks", "writing-pens", "stationery-craft"],
    "pet-supplies":        ["cat-food", "dog-food", "cats-toys"],
    "garden-outdoor":      ["plants-seeds", "gardening-tools"],
    "musical-instruments": ["acoustic-guitars", "portable-keyboards"],
}

# Daraz answers with a "prove you are human" page after about 50 requests. Stay below that, one page at a time.
PAGES_PER_RUN = 45
PAUSE = (3.0, 6.0)
