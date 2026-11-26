"""Reference resolvers and the token tables for /taobao/*.

The data comes from Taobao's visitor site, the only part of Taobao a signed-out
visitor can open (item.taobao.com, detail.tmall.com, s.taobao.com and every
shop host send a visitor to the sign-in page). It has one site per language:

    zh-CN   https://www.taobao.com/list           the sellers' own text
    zh-TW   https://world.taobao.com              the same records, Traditional script
    en      https://world.taobao.com/lang/en-us   search and product pages only

A product is addressed by the visitor site's own id, a 32-character token
(`SnA2dmxGcWpIZXRWLzJoZ0tCQjdXQT09`): base64 of base64 of one 16-byte cipher
block. The site does not open a product by its numeric Taobao id, and the
token cannot be computed from it; every list row carries both (`id` and
`item_id`), so a product is found through search, a category or a shop.
"""
import base64
import binascii
import re
from urllib.parse import quote, unquote, urlsplit

WORLD = "https://world.taobao.com"
LIST = "https://www.taobao.com/list"
ENGLISH = WORLD + "/lang/en-us"
SUGGEST = "https://suggest.taobao.com/sug"

DEFAULT_LANGUAGE = "zh-CN"
# language -> the site that serves it
SITES = {"zh-CN": LIST, "zh-TW": WORLD, "en": ENGLISH}
CHINESE = ("zh-CN", "zh-TW")

# public sort value -> the site's `sort` token (None = the page without the param: a
# search without one answers exactly as `sort=default` does, and stays a link without a query)
SEARCH_SORTS = {"default": None, "sales": "sales-des", "price_low": "price-asc",
                "price_high": "price-des", "newest": "new-des", "seller_rating": "credit-des"}
CATEGORY_SORTS = {"default": None, "price_low": "price-asc", "newest": "new-des"}
SHOP_SORTS = {"default": None, "sales": "sales-des", "newest": "new-des"}

# public suggestion type -> the suggestion service's `area`
SUGGESTION_TYPES = {"products": "c2c", "shops": "ssrch", "tmall": "b2c"}

BRAND_PROPERTY = "20000"            # a brand is the value of property 20000 in `pvids`
MAX_FILTERS = 10

_TAOBAO_HOST_RE = re.compile(r"(^|\.)(taobao\.com|tmall\.com|tmall\.hk)$")
_ITEM_PATH_RE = re.compile(r"/item/([^/?#]+?)\.htm$")
_CATEGORY_PATH_RE = re.compile(r"/category/(\d+)\.htm$")
_SHOP_PATH_RE = re.compile(r"/dianpu/(\d+)\.htm$")
_SHOP_HOST_RE = re.compile(r"^shop(\d+)\.(?:world\.)?taobao\.com$")
_FILTER_RE = re.compile(r"^\d{1,12}-\d{1,15}$")
_TOKEN_RE = re.compile(r"^[A-Za-z0-9+/]{20,64}={0,2}$")

_NUMERIC_HELP = (
    "Taobao's visitor site does not open a product by its numeric id: pass the `id` "
    "of a row from /taobao/products/search, /taobao/categories/products or "
    "/taobao/shops/products (a 32-character token), or that row's `link`")


def _split(value):
    """A link's (host, path, query); (None, None, None) for a value that is not one."""
    text = value.strip()
    if "://" not in text and not re.match(r"^[\w.-]+\.(com|hk)(/|$)", text):
        return None, None, None
    parts = urlsplit(text if "://" in text else "https://" + text)
    host = (parts.hostname or "").lower()
    return host, unquote(parts.path or ""), parts.query


def _site_link(host):
    if not _TAOBAO_HOST_RE.search(host or ""):
        raise ValueError("this is not a taobao.com link")


def is_product_id(value):
    """True for the visitor site's product id: base64 text of base64 text of
    whole 16-byte blocks."""
    if not isinstance(value, str) or not _TOKEN_RE.match(value):
        return False
    try:
        inner = base64.b64decode(value, validate=True).decode("ascii")
        block = base64.b64decode(inner, validate=True)
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return False
    return bool(block) and len(block) % 16 == 0


def resolve_product(value):
    """A product id of the visitor site, or a product link of it, -> the id.
    A numeric Taobao id (or an item.taobao.com / detail.tmall.com link) is
    refused with the way to get the id."""
    text = (value or "").strip()
    host, path, query = _split(text)
    if host is None:
        if text.isdigit():
            raise ValueError(_NUMERIC_HELP)
        if is_product_id(text):
            return text
        raise ValueError("must be a product id from a /taobao/* list row, or a "
                         "world.taobao.com product link")
    _site_link(host)
    match = _ITEM_PATH_RE.search(path)
    if match and is_product_id(match.group(1)):
        return match.group(1)
    if (match and match.group(1).isdigit()) or re.search(r"(^|&)id=\d+", query or ""):
        raise ValueError(_NUMERIC_HELP)
    raise ValueError("this is not a product link of world.taobao.com "
                     "(https://world.taobao.com/item/<id>.htm)")


def _resolve_number(value, path_re, what, example, host_re=None):
    text = (value or "").strip()
    if text.isdigit() and len(text) <= 15:
        return text
    host, path, _ = _split(text)
    if host is None:
        raise ValueError(f"must be a {what} id (digits) or a taobao.com {what} link")
    _site_link(host)
    match = path_re.search(path) or (host_re.match(host) if host_re else None)
    if not match:
        raise ValueError(f"this is not a {what} link ({example})")
    return match.group(1)


def resolve_category(value):
    """A category id ("50064014") or a category link of the visitor site -> the id."""
    return _resolve_number(value, _CATEGORY_PATH_RE, "category",
                           "https://world.taobao.com/category/<id>.htm")


def resolve_shop(value):
    """A shop id ("72104903"), a shop link of the visitor site
    (/dianpu/<id>.htm) or a shop<id>.taobao.com link -> the shop id."""
    return _resolve_number(value, _SHOP_PATH_RE, "shop",
                           "https://world.taobao.com/dianpu/<id>.htm", _SHOP_HOST_RE)


def resolve_filter(value):
    """One property filter, "<property id>-<value id>" as the search answer's
    `filters` list gives it ("28102-30111")."""
    text = (value or "").strip()
    if not _FILTER_RE.match(text):
        raise ValueError(f"{value!r} is not a filter id: use the `id` of a value in the "
                         "search answer's `filters` (\"28102-30111\")")
    return text


def keyword_slug(query, language):
    """The keyword as the search link carries it. The English site keys its
    pages by a lower-case, hyphen-joined keyword ("phone-case"); the Chinese
    sites take the words as typed."""
    words = " ".join((query or "").split())
    if language == "en":
        words = re.sub(r"[\s_]+", "-", words.lower())
    return words


def _keyword_path(query, language):
    return quote(keyword_slug(query, language), safe="") + ".htm"


def search_url(query, language):
    return f"{SITES[language]}/product/{_keyword_path(query, language)}"


def best_url(query, language):
    return f"{SITES[language]}/product/top-rated/{_keyword_path(query, language)}"


def product_url(product_id, language):
    return f"{SITES[language]}/item/{product_id}.htm"


def category_url(category_id, language):
    return f"{SITES[language]}/category/{category_id}.htm"


def shop_url(shop_id, language):
    return f"{SITES[language]}/dianpu/{shop_id}.htm"


def product_link(product_id):
    """The product's page on the visitor site (the language-neutral address)."""
    return product_url(product_id, "zh-TW") if product_id else None


def taobao_link(item_id):
    """The product's page on taobao.com itself (it asks a visitor to sign in)."""
    return f"https://item.taobao.com/item.htm?id={item_id}" if item_id else None


def shop_link(shop_id):
    return shop_url(shop_id, "zh-TW") if shop_id else None


def category_link(category_id):
    return category_url(category_id, "zh-TW") if category_id else None


def price_range(min_price, max_price):
    """`priceRange` as the site's own filter box writes it: "<min>-<max>",
    the open end left empty on the right and written 0 on the left. None when
    neither bound is given."""
    if min_price is None and max_price is None:
        return None

    def money(value):
        return ("%.2f" % value).rstrip("0").rstrip(".")

    low = money(min_price if min_price is not None else 0)
    return f"{low}-{money(max_price) if max_price is not None else ''}"


def property_filters(brand=None, filters=None):
    """`pvids`: the brand (property 20000) and the property filters, joined by
    a literal comma (an encoded one is ignored by the site). None for none."""
    tokens = ([f"{BRAND_PROPERTY}-{brand}"] if brand else []) + list(filters or [])
    return ",".join(dict.fromkeys(tokens)) or None
