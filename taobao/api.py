"""The /taobao/* endpoint functions (route_glue's route_table calls them with
the schema's loaded kwargs). Each caches its own answer (cache.cached_call,
keyed on the validated params).

Taobao's visitor site shows a signed-out visitor the first page of a list and
nothing behind it, so the list endpoints have no `page`: `total_count` says
how many products the site counts, `count` how many this answer holds. More
of a keyword's products are reached through its sorts, its filters and
/taobao/products/best.

A keyword without results is answered by the site exactly like a record that
does not exist (fetch.py). For the two keyword endpoints that is an empty
list; for a product, a category or a shop it is a 404.
"""
from concurrent.futures import ThreadPoolExecutor

from cache import cached_call
from scraper_utils import fanout
from taobao import cache_config as ttl
from taobao import fetch, parsers, refs

SEARCH_PAGE_SIZE = 20      # the site's own first page of a search and of a category
SHOP_PAGE_SIZE = 60        # and of a shop

# The second page of a product (its English page) is read beside the first.
_pool = ThreadPoolExecutor(max_workers=16, thread_name_prefix="taobao-product")


def _listing(head, parsed):
    products = parsed["products"]
    return {**head, "count": len(products), "total_count": parsed["total_count"], "products": products}


def _parse(parser, html):
    """parser(html). A page that is not the one asked for (the home page in
    place of a list) is the site's failure, not the caller's: NotThePage is a
    ValueError, which route_glue would answer as a 400."""
    try:
        return parser(html)
    except parsers.NotThePage as e:
        raise fetch.TaobaoUpstreamError(str(e))


# ---- products/search ----------------------------------------------------------

def _search(query, language, sort, min_price, max_price, brand, filters):
    head = {"query": query, "language": language, "sort": sort}
    try:
        html = fetch.fetch_search(query, language, refs.SEARCH_SORTS[sort] if language != "en" else None,
                                  refs.property_filters(brand, filters), refs.price_range(min_price, max_price))
    except fetch.TaobaoNotFound:
        return {**head, "keyword": None, "count": 0, "total_count": 0, "products": [],
                "brands": [], "filters": [], "category_path": []}
    parsed = _parse(parsers.parse_search, html)
    return {**_listing({**head, "keyword": parsed["keyword"]}, parsed),
            "brands": parsed["brands"], "filters": parsed["filters"],
            "category_path": parsed["category_path"]}


def products_search(**data):
    return cached_call("taobao.search", data, _search, ttl.SEARCH_CACHE)


# ---- products/best ------------------------------------------------------------

def _best(query, language):
    head = {"query": query, "language": language}
    try:
        parsed = _parse(parsers.parse_best, fetch.fetch_best(query, language))
    except fetch.TaobaoNotFound:
        return {**head, "keyword": None, "count": 0, "total_count": 0, "products": []}
    return _listing({**head, "keyword": parsed["keyword"]}, parsed)


def products_best(**data):
    return cached_call("taobao.best", data, _best, ttl.BEST_CACHE)


# ---- products/details ---------------------------------------------------------

def _english_page(product):
    return parsers.parse_product_page(fetch.fetch_product(product, "en"))


def _product(product):
    english = fanout.soft(lambda: _english_page(product), None,
                          (fetch.TaobaoUpstreamError, fetch.TaobaoNotFound, parsers.NotThePage))

    def chinese():
        try:
            return parsers.parse_product_page(fetch.fetch_product(product, refs.DEFAULT_LANGUAGE))
        except parsers.NotThePage:
            raise fetch.TaobaoNotFound(f"product {product} not found")

    chinese_page, english_page = fanout.on_pool_caller_first(_pool, [chinese, english])
    return parsers.merge_product(product, chinese_page, english_page)


def _product_ttl(data, result):
    return ttl.PRODUCT_CACHE if result.get("is_title_complete") else ttl.PARTIAL_PRODUCT_CACHE


def product_details(**data):
    return cached_call("taobao.product", data, _product, _product_ttl)


# ---- categories ---------------------------------------------------------------

def _category_products(category, sort, min_price, max_price, language):
    html = fetch.fetch_category(category, language, refs.CATEGORY_SORTS[sort],
                                refs.price_range(min_price, max_price))
    parsed = _parse(parsers.parse_category, html)
    return _listing({"category": parsed["category"], "language": language, "sort": sort}, parsed)


def categories_products(**data):
    return cached_call("taobao.category", data, _category_products, ttl.CATEGORY_CACHE)


def _categories_list():
    categories = _parse(parsers.parse_categories, fetch.fetch_home())
    return {"count": len(categories), "categories": categories}


def categories_list(**data):
    return cached_call("taobao.categories", data, _categories_list, ttl.CATEGORIES_CACHE)


# ---- shops/products -----------------------------------------------------------

def _shop_products(shop, sort, language):
    parsed = _parse(parsers.parse_shop, fetch.fetch_shop(shop, language, refs.SHOP_SORTS[sort]))
    return _listing({"shop": parsed["shop"], "language": language, "sort": sort}, parsed)


def shops_products(**data):
    return cached_call("taobao.shop", data, _shop_products, ttl.SHOP_CACHE)


# ---- products/suggestions -----------------------------------------------------

def _suggestions(query, type):
    suggestions = parsers.parse_suggestions(fetch.fetch_suggestions(query, refs.SUGGESTION_TYPES[type]))
    return {"query": query, "type": type, "count": len(suggestions), "suggestions": suggestions}


def products_suggestions(**data):
    return cached_call("taobao.suggestions", data, _suggestions, ttl.SUGGESTIONS_CACHE)
