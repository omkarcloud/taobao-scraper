"""Cache TTL per /taobao/* endpoint (cache.py, keyed on the validated params)."""
from datetime import timedelta

# Search results reorder with sales and promotions through the day.
SEARCH_CACHE = timedelta(hours=1)
# The top-rated page of a keyword is a monthly ranking ("月销口碑"); its prices still move daily.
BEST_CACHE = timedelta(hours=6)
# A product page: the price follows promotions, the rest is stable.
PRODUCT_CACHE = timedelta(hours=3)
# A product whose English page could not be read is kept only briefly, so the
# full title and the description arrive with the next call.
PARTIAL_PRODUCT_CACHE = timedelta(minutes=10)
# A category's first page, like a search.
CATEGORY_CACHE = timedelta(hours=1)
# The home page's category list changes with site redesigns, not daily.
CATEGORIES_CACHE = timedelta(days=7)
# A shop's first page: new products arrive a few times a day at most.
SHOP_CACHE = timedelta(hours=3)
# Suggestions follow search trends over days.
SUGGESTIONS_CACHE = timedelta(hours=24)
