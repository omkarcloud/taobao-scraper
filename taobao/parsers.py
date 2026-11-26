"""HTML / JSON -> clean dicts for every /taobao/* endpoint. Pure functions, no I/O.

Every page of Taobao's visitor site carries its data in one script
(`window.__ICE_APP_CONTEXT__`): `loaderData.<route>.data.httpData` holds the
modules of the page, `pageData` what the page was asked for. The routes:

    taglist-pc   a search page and a category page   itemListModuleResponse, navigatorModuleResponse
    sales-pc     the top-rated page of a keyword     itemContentListModuleResponse + itemListModuleResponse
    pdp-pc       a product page                      normalItemResponse
    shop-pc      a shop page                         shopListModuleResponse + itemListModuleResponse
    /            the home page                       (its categories are plain links in the HTML)

Fixtures (fixtures/, raw answers as the site sent them; pages fetched through
residential exits, 2026-11-26):

    search_zh_cn_phone_case.html          search 手机壳 on the zh-CN site
    search_zh_cn_brand_filter.html        the same with one brand filter
    search_zh_cn_price_low.html           the same sorted by price, low first
    search_en_phone_case.html             search phone-case on the English site (sold counts, no filters)
    best_zh_cn_phone_case.html            the top-rated page of 手机壳
    category_zh_cn_50064014.html          a category page
    shop_zh_cn_72104903.html              a shop page (Tmall flagship store)
    product_zh_cn_tmall_1078907312106.html / product_en_tmall_1078907312106.html
                                          one Tmall product, Chinese and English page
    product_zh_tw_taobao_no_review_1103159789155.html / product_en_taobao_untranslated_1103159789155.html
                                          one Taobao product without a review, whose English page keeps the Chinese title
    home_categories.html                  the home page (also what a missing record redirects to)
    blocked_punish.html                   the sign-in page a distrusted address gets
    suggest_products_nike.json, suggest_shops.json, suggest_tmall.json, suggest_none.json

Units: prices are CNY in whole yuan (the rows also carry fen: `priceFen`).
Times are written in China time without an offset and returned in UTC.
"""
import re
from html import unescape

from scraper_utils.dates import wall_clock_utc
from scraper_utils.pages import ice_app_context
from scraper_utils.text import clean, html_to_text, multiline, text_list
from scraper_utils.values import as_dict, as_list, g, number, scaled_number, to_int
from taobao import refs

SITE_ZONE = "Asia/Shanghai"
MASKED_NAME = "***"                 # how the site prints every reviewer's name

_CATEGORY_HREF_RE = re.compile(r"/category/(\d+)\.htm")
_CATEGORY_LINK_RE = re.compile(
    r'<a class="category-link" href="https://world\.taobao\.com/category/(\d+)\.htm"[^>]*>([^<]*)</a>')
_CATEGORY_GROUP_RE = re.compile(r'<div class="category">(.*?)</div>', re.S)
_IMG_SRC_RE = re.compile(r'<img\b[^>]*?\bsrc=["\']([^"\']+)["\']', re.I)
_SPACER = "spaceball.gif"           # the 1-pixel anchor a description marks its sections with
_DATE_DOTS_RE = re.compile(r"^(\d{4})\.(\d{2})\.(\d{2})")
# The Chinese product page sums its reviews up in one sentence (its meta description):
# "…，选购<short name>，1000+用户购后写下真实评论，其中25人说它价格很低，100人说它质量效果很好…"
_SHORT_NAME_RE = re.compile(r"[选選][购購]([^，,]+)[，,]")
_REVIEW_COUNT_RE = re.compile(r"([\d,.]+[万萬]?\+?)\s*用[户戶][购購]后")
_REVIEW_TAG_RE = re.compile(r"(\d+)人[说說]它([^，,。]+)")
_ELLIPSIS = "..."

RATING_NAMES = {"desc": "description", "serv": "service", "post": "shipping", "store": "overall"}
SELLER_TYPES = {"B": "tmall", "C": "taobao"}


class NotThePage(ValueError):
    """The HTML is not the page the parser was written for."""


# ---- small value helpers ------------------------------------------------------

def _id(value):
    """An id as text ("72104903"); None for nothing."""
    if value is None or isinstance(value, bool) or value == "":
        return None
    return str(value).strip() or None


def _link(value):
    """A link with a scheme: the site writes many as `//img.alicdn.com/…`."""
    text = clean(value)
    if not text:
        return None
    return "https:" + text if text.startswith("//") else text


def _utc(value):
    """'2026.11.03 10:24' / '2012-05-28 11:41:20' (China time) -> '2026-11-03T02:24:00Z'."""
    text = clean(value)
    if not text:
        return None
    return wall_clock_utc(_DATE_DOTS_RE.sub(r"\1-\2-\3", text), SITE_ZONE)


def _name(value):
    """A person's name; None for the mask the site prints instead of it."""
    text = clean(value)
    return None if not text or set(text) == {"*"} else text


def _label(value):
    """A promotion's name ("特价秒杀"); None for the bare code ("0") some rows carry instead."""
    text = clean(value)
    return None if not text or text.isdigit() else text


def page(html, route):
    """(httpData, pageData) of the page's `route`; NotThePage when the HTML
    is another page (the home page, a sign-in page)."""
    context = ice_app_context(html) or {}
    data = as_dict(g(context, "loaderData", route, "data", default=None))
    http = as_dict(data.get("httpData"))
    if not http:
        raise NotThePage(f"no {route} data in the page")
    return http, as_dict(data.get("pageData"))


# ---- list rows ----------------------------------------------------------------

def _review_tags(raw):
    tags = []
    for tag in as_list(raw):
        name = clean(as_dict(tag).get("tagWord"))
        if name:
            tags.append({"name": name, "count": to_int(tag.get("count"))})
    return tags


def product_row(raw):
    """One product of a search, category, shop or top-rated list."""
    raw = as_dict(raw)
    product_id = clean(raw.get("itemIdStr"))
    item_id = _id(raw.get("itemId"))
    price = number(raw.get("discntPriceYuan"))
    if price is None:
        price = number(raw.get("priceZKYuanDouble"))
    shop_id = _id(raw.get("shopId"))
    return {
        "id": product_id,
        "item_id": item_id,
        "title": clean(raw.get("itemName")),
        "link": refs.product_link(product_id),
        "taobao_link": refs.taobao_link(item_id),
        "image": _link(raw.get("picUrlFull") or raw.get("picUrl")),
        "pricing": {
            "price": price,
            "original_price": number(raw.get("priceYuanDouble")),
            # Always yuan: the English site labels the row with the visitor's own
            # currency (`priceCurrency`: "TWD" from Taiwan) while the amount stays CNY.
            "currency": "CNY",
            "price_hkd": number(raw.get("priceZKDoubleHKD")),
            "price_twd": number(raw.get("priceZKDoubleTWD")),
            "promotion": _label(raw.get("discntType")),
        },
        "sold_30_days": scaled_number(raw.get("soldCount30Day")) if raw.get("soldCount30Day") else None,
        "is_free_shipping": raw.get("freeShipping") if isinstance(raw.get("freeShipping"), bool) else None,
        "is_area_limited": raw.get("areaLimit") if isinstance(raw.get("areaLimit"), bool) else None,
        "selling_points": text_list([v for _, v in sorted(as_dict(raw.get("sellPointMap")).items())]),
        "review_tags": _review_tags(raw.get("commentTagDOList") or raw.get("commentTagList")),
        "category": {"id": _id(raw.get("backCatId")), "root_id": _id(raw.get("backCatIdL1"))},
        # `description_score`: how well the shop's products match their descriptions (0-5),
        # the score the site prints on a list row
        "shop": {"id": shop_id, "name": clean(raw.get("shopName")), "link": refs.shop_link(shop_id),
                 "description_score": number(raw.get("descriptionMatchScore"))},
    }


def _rows(http):
    return [product_row(raw) for raw in as_list(g(http, "itemListModuleResponse", "itemList", default=None))
            if as_dict(raw).get("itemIdStr")]


def _total(http):
    return to_int(g(http, "itemListModuleResponse", "page", "totalCount", default=None))


def category_path(http):
    """The category crumbs of a page, root first: [{id, name, link}]."""
    path = []
    for crumb in as_list(g(http, "breadcrumbModuleResponse", "breadcrumbList", default=None)):
        match = _CATEGORY_HREF_RE.search(as_dict(crumb).get("href") or "")
        if match:
            path.append({"id": match.group(1), "name": clean(crumb.get("name")),
                         "link": refs.category_link(match.group(1))})
    return path


# ---- products/search ----------------------------------------------------------

def _facets(http):
    nav = as_dict(http.get("navigatorModuleResponse"))
    brands = [{"id": _id(b.get("brandId")), "name": clean(b.get("brandName")),
               "product_count": to_int(b.get("count"))}
              for b in map(as_dict, as_list(nav.get("brandList"))) if b.get("brandId")]
    filters = []
    for prop in map(as_dict, as_list(nav.get("propertyList"))):
        prop_id = _id(prop.get("propertyId"))
        values = [{"id": f"{prop_id}-{v.get('valueId')}", "name": clean(v.get("valueName"))}
                  for v in map(as_dict, as_list(prop.get("valueList"))) if v.get("valueId")]
        if prop_id and values:
            filters.append({"id": prop_id, "name": clean(prop.get("propertyName")), "values": values})
    return brands, filters


def parse_search(html):
    """A search page -> {keyword, total_count, products, brands, filters, category_path}.
    `keyword` is the search term as the site reads it; `filters` lists the
    property filters, each value's `id` being what the `filters` param takes."""
    http, _ = page(html, "taglist-pc")
    brands, filters = _facets(http)
    return {
        "keyword": clean(g(http, "metaModuleResponse", "keyword", default=None)),
        "total_count": _total(http),
        "products": _rows(http),
        "brands": brands,
        "filters": filters,
        "category_path": category_path(http),
    }


# ---- products/best ------------------------------------------------------------

def _best_reviews(raw):
    reviews = []
    for review in map(as_dict, as_list(as_dict(raw).get("commentDetailList"))):
        text = multiline(review.get("commentContent"))
        if text:
            reviews.append({"text": text, "variant": clean(review.get("skuWord")),
                            "user_name": _name(review.get("userNick")),
                            "posted_at": _utc(review.get("createTime"))})
    return reviews


def _questions(raw):
    questions = []
    for ask in map(as_dict, as_list(raw)):
        question = multiline(ask.get("askContent"))
        if not question:
            continue
        answers = [{"text": multiline(a.get("answerContent")), "user_name": _name(a.get("userNick")),
                    "answered_at": _utc(a.get("createTime"))}
                   for a in map(as_dict, as_list(ask.get("answerList"))) if multiline(a.get("answerContent"))]
        questions.append({"question": question, "asked_at": _utc(ask.get("createTime")), "answers": answers})
    return questions


def parse_best(html):
    """The top-rated page of a keyword -> {keyword, total_count, products}.
    The first products (5 on a full page) are the ones the page features:
    they carry `reviews`, `review_tags` and `questions`; on the rest
    `reviews` and `questions` are null."""
    http, page_data = page(html, "sales-pc")
    products = []
    for content in map(as_dict, as_list(g(http, "itemContentListModuleResponse", "itemList", default=None))):
        row = product_row(content.get("item"))
        if not row["id"]:
            continue
        comment = as_dict(content.get("comment"))
        row["review_tags"] = _review_tags(comment.get("commentTagList")) or row["review_tags"]
        row["reviews"] = _best_reviews(comment)
        row["questions"] = _questions(content.get("ask"))
        products.append(row)
    featured = {row["id"] for row in products}
    for row in _rows(http):
        if row["id"] not in featured:
            products.append({**row, "reviews": None, "questions": None})
    return {
        # the page's own keyword: its meta keyword adds "口碑推荐" (top-rated picks) to it
        "keyword": clean(page_data.get("keyword")) or clean(g(http, "metaModuleResponse", "keyword", default=None)),
        "total_count": _total(http),
        "products": products,
    }


# ---- categories ---------------------------------------------------------------

def parse_category(html):
    """A category page -> {category: {id, name, link, path}, total_count, products}."""
    http, page_data = page(html, "taglist-pc")
    path = category_path(http)
    category_id = _id(page_data.get("categoryId")) or (path[-1]["id"] if path else None)
    name = next((c["name"] for c in path if c["id"] == category_id), None)
    return {
        "category": {"id": category_id,
                     "name": name or clean(g(http, "metaModuleResponse", "keyword", default=None)),
                     "link": refs.category_link(category_id),
                     "path": path},
        "total_count": _total(http),
        "products": _rows(http),
    }


def parse_categories(html):
    """The home page -> the site's category list, in page order:
    [{id, name, link, group}]. `group` numbers the block a category stands in
    (the home page prints them in blocks of related categories)."""
    categories, seen = [], set()
    for group, block in enumerate(_CATEGORY_GROUP_RE.findall(html or ""), 1):
        for category_id, name in _CATEGORY_LINK_RE.findall(block):
            name = clean(unescape(name).rstrip("/ "))
            if category_id in seen or not name:
                continue
            seen.add(category_id)
            categories.append({"id": category_id, "name": name,
                               "link": refs.category_link(category_id), "group": group})
    if not categories:
        raise NotThePage("no category list in the page")
    return categories


# ---- shops --------------------------------------------------------------------

def _shop(shop_id=None, name=None, logo=None, seller_id=None, ratings=None, **more):
    """One shop, the same keys from a shop page and from a product page."""
    shop_id = _id(shop_id)
    return {
        "id": shop_id,
        "name": clean(name),
        "link": refs.shop_link(shop_id),
        "taobao_link": f"https://shop{shop_id}.taobao.com/" if shop_id else None,
        "logo": _link(logo),
        "seller_id": _id(seller_id),
        "type": more.get("type"),
        "credit_level": more.get("credit_level"),
        "opened_at": more.get("opened_at"),
        "product_count": more.get("product_count"),
        "new_product_count": more.get("new_product_count"),
        "ratings": {"description": None, "service": None, "shipping": None, "overall": None,
                    **(ratings or {})},
    }


def parse_shop(html):
    """A shop page -> {shop, total_count, products}."""
    http, _ = page(html, "shop-pc")
    raw = as_dict(next(iter(as_list(g(http, "shopListModuleResponse", "shopList", default=None))), None))
    total = _total(http)
    if not raw.get("shopId"):
        raise NotThePage("no shop in the page")
    shop = _shop(raw.get("shopId"), raw.get("shopName"), raw.get("picUrl"), raw.get("sellerId"),
                 {"description": number(raw.get("descriptionMatchScore")),
                  "service": number(raw.get("serviceScore")),
                  "shipping": number(raw.get("deliverScore"))},
                 product_count=total)
    # the rows of a shop page do not name their shop: it is this one
    own = {"id": shop["id"], "name": shop["name"], "link": shop["link"],
           "description_score": shop["ratings"]["description"]}
    products = [{**row, "shop": own} for row in _rows(http)]
    return {"shop": shop, "total_count": total, "products": products}


# ---- products/details ---------------------------------------------------------

def _seller(raw):
    raw = as_dict(raw)
    ratings = {}
    for score in map(as_dict, as_list(raw.get("evaluates"))):
        key = RATING_NAMES.get(score.get("type"))
        if key:
            ratings[key] = number(score.get("score"))
    return _shop(raw.get("shopId"), raw.get("shopName"), raw.get("shopIcon"), raw.get("userId"), ratings,
                 type=SELLER_TYPES.get(raw.get("sellerType")),
                 credit_level=to_int(raw.get("creditLevel")),
                 opened_at=_utc(raw.get("starts")),
                 product_count=to_int(raw.get("allItemCount")),
                 new_product_count=to_int(raw.get("newItemCount")))


def _reviews(raw):
    reviews = []
    for review in map(as_dict, as_list(as_dict(raw).get("rateList"))):
        text = multiline(review.get("content"))
        if text:
            reviews.append({"rating": number(review.get("commentScore")), "text": text,
                            "variant": clean(review.get("skuInfo")),
                            "user_name": _name(review.get("userName")),
                            "posted_at": _utc(review.get("dateTime"))})
    return reviews


def _review_summary(text):
    """(short title, review count, review tags) from the sentence the Chinese
    product page sums its reviews up in; (None, None, []) for a page without
    it. A count the site rounds ("1000+") is returned as its floor."""
    text = clean(text) or ""
    name = _SHORT_NAME_RE.search(text)
    short = clean(name.group(1)) if name else None
    if short and short.endswith(_ELLIPSIS):
        short = None                                        # the cut title again, not a name
    count = _REVIEW_COUNT_RE.search(text)
    total = None
    if count:
        figure = count.group(1).rstrip("+")
        # rounded: 1.13 * 10000 is 11299.999… as a float, and to_int() cuts
        total = round((scaled_number(figure[:-1]) or 0) * 10000) if figure[-1] in "万萬" else scaled_number(figure)
    tags = [{"name": clean(word), "count": to_int(number_)} for number_, word in _REVIEW_TAG_RE.findall(text)]
    return short, to_int(total), tags


def description_images(description_html):
    """The pictures of a product's description HTML, in order, without the
    1-pixel section anchors (`<img class="desc_anchor" src="…/spaceball.gif">`)."""
    return text_list([_link(src) for src in _IMG_SRC_RE.findall(description_html or "")
                      if _SPACER not in src])


def parse_product_page(html):
    """One product page (any language) -> the fields that page carries. The
    Chinese pages cut the title after 10 characters (`is_title_cut`) and carry
    the first review; the English page carries the full title (in English
    where Taobao has a translation, else as the seller wrote it) and the
    description. merge_product() joins the two."""
    http, page_data = page(html, "pdp-pc")
    normal = as_dict(http.get("normalItemResponse"))
    item = as_dict(normal.get("item"))
    if normal.get("itemExist") is False or not item:
        raise NotThePage("no product in the page")
    title = clean(item.get("title"))
    is_cut = bool(title) and title.endswith(_ELLIPSIS)
    description_html = item.get("itemDesc") or normal.get("itemDesc") or ""
    price = as_dict(normal.get("itemPrice"))
    rate = as_dict(normal.get("rate"))
    item_id = _id(item.get("itemId") or page_data.get("itemId"))
    short_title, review_count, review_tags = _review_summary(g(http, "metaModuleResponse", "description", default=None))
    return {
        "item_id": item_id,
        "short_title": short_title,
        "review_count": review_count,
        "review_tags": review_tags,
        "title": title[:-len(_ELLIPSIS)].rstrip() if is_cut else title,
        "is_title_cut": is_cut,
        "type": clean(item.get("seoItemType")),
        "images": text_list([_link(image) for image in as_list(item.get("images"))]),
        "description": html_to_text(description_html) if description_html else None,
        "description_images": description_images(description_html),
        "pricing": {
            "price": number(price.get("promotionPrice")),
            "original_price": number(price.get("originalPrice")),
            "currency": "CNY",
            "has_price_range": price.get("hasRangePrice") if isinstance(price.get("hasRangePrice"), bool) else None,
        },
        "is_free_shipping": normal.get("freeShipping") if isinstance(normal.get("freeShipping"), bool) else None,
        "is_area_limited": normal.get("areaLimit") if isinstance(normal.get("areaLimit"), bool) else None,
        "location": clean(item.get("location")),
        "category": {"id": _id(item.get("categoryId")), "root_id": _id(item.get("rootCategoryId")),
                     "path": category_path(http)},
        "payment_methods": text_list([as_dict(p).get("name") for p in as_list(g(normal, "itemTrade", "paymentList", default=None))]),
        "coupon_link": _link(g(normal, "coupon", "coupon", "itemUrl", default=None)),
        "reviews": _reviews(rate),
        "has_more_reviews": rate.get("hasNextPage") if isinstance(rate.get("hasNextPage"), bool) else None,
        "shop": _seller(normal.get("seller")),
    }


def merge_product(product_id, chinese, english=None):
    """The product as /taobao/products/details answers it, from the Chinese
    page's fields and (when it could be read) the English page's.

    From the English page: the full title, the description and a second
    picture. From the Chinese page: everything else (the short title and the
    review counts its summary sentence gives,  category names, ships-from city, payment
    methods, the first review, the shop's scores in the site's own three
    kinds). Where one page lacks a value the other's is used."""
    english = english or {}

    def pick(key, first=chinese, second=english):
        value = first.get(key)
        return value if value not in (None, [], "") else second.get(key)

    full = english if english.get("title") and not english.get("is_title_cut") else chinese
    item_id = chinese.get("item_id") or english.get("item_id")
    shop = dict(chinese.get("shop") or english.get("shop") or _shop())
    other = as_dict(english.get("shop"))
    shop["ratings"] = {key: value if value is not None else as_dict(other.get("ratings")).get(key)
                       for key, value in shop["ratings"].items()}
    pricing = dict(chinese.get("pricing") or english.get("pricing") or {})
    category = dict(chinese.get("category") or english.get("category") or {})
    # each page shows one picture, and not always the same one
    images = list(dict.fromkeys((chinese.get("images") or []) + (english.get("images") or [])))
    return {
        "id": product_id,
        "item_id": item_id,
        "title": full.get("title"),
        "is_title_complete": bool(full.get("title")) and not full.get("is_title_cut"),
        "short_title": pick("short_title"),
        "link": refs.product_link(product_id),
        "taobao_link": refs.taobao_link(item_id),
        "type": pick("type"),
        "image": next(iter(images), None),
        "images": images,
        "description": pick("description", english, chinese),
        "description_images": pick("description_images", english, chinese) or [],
        "pricing": {"price": pricing.get("price"), "original_price": pricing.get("original_price"),
                    "currency": pricing.get("currency") or "CNY",
                    "has_price_range": pricing.get("has_price_range")},
        "is_free_shipping": pick("is_free_shipping"),
        "is_area_limited": pick("is_area_limited"),
        "location": pick("location"),
        "category": {"id": category.get("id"), "root_id": category.get("root_id"),
                     "path": category.get("path") or []},
        "payment_methods": pick("payment_methods") or [],
        "coupon_link": pick("coupon_link"),
        "review_count": pick("review_count"),
        "review_tags": pick("review_tags") or [],
        "reviews": pick("reviews") or [],
        "has_more_reviews": pick("has_more_reviews"),
        "shop": shop,
    }


# ---- products/suggestions -----------------------------------------------------

def parse_suggestions(payload):
    """The suggestion service's answer -> [{suggestion, refinements}], in the
    site's order. `refinements` are the extra words the search box offers
    beside that suggestion (the answer's `magic` block names the row by its
    1-based position)."""
    payload = as_dict(payload)
    extra = {}
    for block in map(as_dict, as_list(payload.get("magic"))):
        words = text_list([as_dict(tag).get("title") for group in as_list(block.get("data"))
                           for tag in as_list(group)])
        index = to_int(block.get("index"))
        if index and words:
            extra[index] = words
    suggestions = []
    for position, row in enumerate(as_list(payload.get("result")), 1):
        text = clean(row[0] if isinstance(row, list) and row else row if isinstance(row, str) else None)
        if text:
            suggestions.append({"suggestion": text, "refinements": extra.get(position, [])})
    return suggestions
