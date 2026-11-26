"""Offline tests for the Taobao parsers, the link builders and the value helpers."""
import json
import os

import pytest

from taobao import parsers, refs

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
TULAS = "SnA2dmxGcWpIZXRWLzJoZ0tCQjdXQT09"

ROW_KEYS = ["id", "item_id", "title", "link", "taobao_link", "image", "pricing", "sold_30_days",
            "is_free_shipping", "is_area_limited", "selling_points", "review_tags", "category", "shop"]


def read(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as f:
        return f.read()


def read_json(name):
    return json.loads(read(name))


# ---- products/search ----------------------------------------------------------

def test_search_reads_twenty_products_the_total_and_the_filters():
    result = parsers.parse_search(read("search_zh_cn_phone_case.html"))
    assert result["keyword"] == "手机壳"
    assert result["total_count"] == 57718
    assert len(result["products"]) == 20
    assert [c["name"] for c in result["category_path"]] == ["3C数码配件市场", "手机配件", "保护套/壳"]
    assert result["category_path"][-1]["link"] == "https://world.taobao.com/category/150704.htm"
    brand = result["brands"][0]
    assert set(brand) == {"id", "name", "product_count"} and brand["id"].isdigit() and brand["product_count"] > 0
    prop = result["filters"][0]
    assert prop["id"] == "28102" and prop["values"][0]["id"].startswith("28102-")
    assert all(refs.resolve_filter(v["id"]) for f in result["filters"] for v in f["values"])


def test_search_row_has_every_key_in_order_and_clean_values():
    row = parsers.parse_search(read("search_zh_cn_phone_case.html"))["products"][0]
    assert list(row) == ROW_KEYS
    assert row["id"] == TULAS and row["item_id"] == "1078907312106"
    assert row["title"].startswith("【新款18勃艮第红色】图拉斯雪雾适用iPhone18ProMax手机壳")
    assert row["link"] == f"https://world.taobao.com/item/{TULAS}.htm"
    assert row["taobao_link"] == "https://item.taobao.com/item.htm?id=1078907312106"
    assert row["image"].startswith("https://img.alicdn.com/")
    assert row["pricing"] == {"price": 129.42, "original_price": 129.42, "currency": "CNY",
                              "price_hkd": 153.7, "price_twd": 648.92, "promotion": "新品促销"}
    assert row["sold_30_days"] is None                      # the Chinese sites publish no sold count
    assert row["is_free_shipping"] is False and row["is_area_limited"] is False
    assert row["category"] == {"id": "150704", "root_id": "50008090"}
    assert row["shop"] == {"id": "72104903", "name": "图拉斯数码旗舰店",
                           "link": "https://world.taobao.com/dianpu/72104903.htm", "description_score": 4.76}


def test_search_rows_carry_selling_points_and_review_tags_where_the_site_has_them():
    rows = parsers.parse_search(read("search_zh_cn_phone_case.html"))["products"]
    assert any(row["selling_points"] for row in rows)
    tagged = [row for row in rows if row["review_tags"]]
    assert tagged and set(tagged[0]["review_tags"][0]) == {"name", "count"}
    assert all(isinstance(row["selling_points"], list) and isinstance(row["review_tags"], list) for row in rows)


def test_search_with_a_brand_filter_returns_that_brand():
    result = parsers.parse_search(read("search_zh_cn_brand_filter.html"))
    assert result["total_count"] == 384
    assert len({row["shop"]["id"] for row in result["products"]}) <= 3      # one brand's own shops


def test_search_sorted_by_price_starts_with_the_cheapest():
    prices = [row["pricing"]["price"] for row in parsers.parse_search(read("search_zh_cn_price_low.html"))["products"]]
    assert len(prices) == 20 and min(prices) <= 2.5 and sorted(prices)[10] <= 5     # roughly ordered, like the site


def test_english_search_has_english_titles_sold_counts_and_no_filters():
    result = parsers.parse_search(read("search_en_phone_case.html"))
    assert result["keyword"] == "phone-case" and len(result["products"]) == 20
    assert result["brands"] == [] and result["filters"] == []
    row = result["products"][0]
    assert list(row) == ROW_KEYS
    assert row["title"].startswith("Tulas Pivot Shell")
    assert row["sold_30_days"] == 510000                    # "510K+"
    # the row is labelled TWD (the page was fetched from Taiwan) but the amounts are yuan
    assert row["pricing"]["currency"] == "CNY"
    assert row["pricing"]["price"] == 267.64 and row["pricing"]["original_price"] == 535.29
    assert row["pricing"]["price_twd"] == 1341.97


# ---- products/best ------------------------------------------------------------

def test_best_lists_the_featured_products_first_with_reviews_and_questions():
    result = parsers.parse_best(read("best_zh_cn_phone_case.html"))
    products = result["products"]
    assert len(products) == 45 and len({p["id"] for p in products}) == 45
    assert result["total_count"] == 57718 and result["keyword"] == "手机壳"
    featured = products[0]
    assert list(featured) == ROW_KEYS + ["reviews", "questions"]
    assert len(featured["reviews"]) == 4 and len(featured["questions"]) == 5
    assert featured["reviews"][0] == {"text": "这价格，尺寸合适超预期，有指纹也很正常，已经很不错了。",
                                      "variant": "【气囊防摔*透明色】防摔壳（2个装）",
                                      "user_name": None, "posted_at": "2021-11-17T12:49:05Z"}
    question = featured["questions"][0]
    assert question["question"].startswith("用这个手机壳") and question["asked_at"] == "2021-06-14T01:43:06Z"
    assert question["answers"][0] == {"text": "不会", "user_name": None, "answered_at": "2021-06-14T09:40:35Z"}
    assert featured["review_tags"][0] == {"name": "边边不锋利", "count": 6}
    assert [bool(p["reviews"]) for p in products[:5]] == [True] * 5
    assert all(p["reviews"] is None and p["questions"] is None for p in products[5:])


# ---- categories ---------------------------------------------------------------

def test_category_page_names_the_category_and_its_path():
    result = parsers.parse_category(read("category_zh_cn_50064014.html"))
    assert result["category"]["id"] == "50064014" and result["category"]["name"] == "矿泉水/纯净水"
    assert [c["id"] for c in result["category"]["path"]] == ["50049280", "50063546", "50063418", "50064014"]
    assert result["total_count"] == 2444 and len(result["products"]) == 20
    assert list(result["products"][0]) == ROW_KEYS


def test_home_page_lists_the_categories():
    categories = parsers.parse_categories(read("home_categories.html"))
    assert len(categories) == 107 and len({c["id"] for c in categories}) == 107
    assert categories[0] == {"id": "16", "name": "女裝", "link": "https://world.taobao.com/category/16.htm", "group": 1}
    assert categories[-1]["group"] == 35
    assert not any(c["name"].endswith("/") for c in categories)


# ---- shops --------------------------------------------------------------------

def test_shop_page_reads_the_shop_and_sixty_products():
    result = parsers.parse_shop(read("shop_zh_cn_72104903.html"))
    assert result["shop"] == {
        "id": "72104903", "name": "图拉斯数码旗舰店", "link": "https://world.taobao.com/dianpu/72104903.htm",
        "taobao_link": "https://shop72104903.taobao.com/",
        "logo": "https://img.alicdn.com/imgextra/i1/896588234/O1CN01mjs2112AhEHraatkt_!!896588234.jpg",
        "seller_id": "896588234", "type": None, "credit_level": None, "opened_at": None,
        "product_count": 171, "new_product_count": None,
        "ratings": {"description": 4.7, "service": 4.8, "shipping": 4.8, "overall": None}}
    assert result["total_count"] == 171 and len(result["products"]) == 60
    assert all(row["shop"] == {"id": "72104903", "name": "图拉斯数码旗舰店", "description_score": 4.7,
                               "link": "https://world.taobao.com/dianpu/72104903.htm"} for row in result["products"])


# ---- products/details ---------------------------------------------------------

def test_chinese_product_page_cuts_the_title_and_carries_the_first_review():
    page = parsers.parse_product_page(read("product_zh_cn_tmall_1078907312106.html"))
    assert page["title"] == "【新款18勃艮第红色" and page["is_title_cut"] is True
    assert page["item_id"] == "1078907312106" and page["type"] == "tmall"
    assert page["location"] == "广东东莞"
    assert page["pricing"] == {"price": 129.42, "original_price": 129.42, "currency": "CNY", "has_price_range": False}
    assert page["payment_methods"] == ["蚂蚁花呗", "信用卡支付", "集分宝"]
    assert page["reviews"][0]["rating"] == 5 and page["reviews"][0]["posted_at"] == "2026-11-03T02:24:00Z"
    assert page["reviews"][0]["user_name"] is None          # the site prints *** for every reviewer
    assert page["has_more_reviews"] is True
    assert page["description"] is None and page["description_images"] == []
    assert [c["name"] for c in page["category"]["path"]] == ["阿里B2C商城", "手机及配件", "手机配件", "保护套/硅胶套"]


def test_merged_product_takes_title_and_description_from_the_english_page():
    chinese = parsers.parse_product_page(read("product_zh_cn_tmall_1078907312106.html"))
    english = parsers.parse_product_page(read("product_en_tmall_1078907312106.html"))
    product = parsers.merge_product(TULAS, chinese, english)
    assert list(product) == ["id", "item_id", "title", "is_title_complete", "short_title", "link", "taobao_link",
                             "type", "image", "images", "description", "description_images", "pricing",
                             "is_free_shipping", "is_area_limited", "location", "category", "payment_methods",
                             "coupon_link", "review_count", "review_tags", "reviews", "has_more_reviews", "shop"]
    assert product["short_title"] == "图拉斯雪雾壳强抗指纹"
    assert product["review_count"] == 1000                  # "1000+用户购后写下真实评论"
    assert product["review_tags"][0] == {"name": "价格很低", "count": 25} and len(product["review_tags"]) == 8
    assert len(product["images"]) == 2                      # one picture from each page
    assert product["title"].startswith("【New 18 Burgundy Red】Tulas Snow Mist Case for iPhone 18 Pro Max")
    assert product["is_title_complete"] is True
    assert len(product["description_images"]) == 7
    assert all(link.startswith("https://img.alicdn.com/") for link in product["description_images"])
    assert product["image"] == product["images"][0] and all(i.startswith("https://") for i in product["images"])
    assert product["location"] == "广东东莞"               # the Chinese page's value wins
    assert product["coupon_link"].startswith("https://s.click.taobao.com/")
    shop = product["shop"]
    assert shop["id"] == "72104903" and shop["seller_id"] == "896588234" and shop["type"] == "tmall"
    assert shop["credit_level"] == 20 and shop["opened_at"] == "2012-05-28T03:41:20Z"
    assert shop["product_count"] > 200 and shop["new_product_count"] > 0
    # description / service / shipping from the Chinese page, the overall score only the English page has
    assert shop["ratings"] == {"description": 4.7, "service": 4.8, "shipping": 4.8, "overall": 5}


def test_product_without_review_or_translation():
    chinese = parsers.parse_product_page(read("product_zh_tw_taobao_no_review_1103159789155.html"))
    english = parsers.parse_product_page(read("product_en_taobao_untranslated_1103159789155.html"))
    assert chinese["reviews"] == [] and chinese["has_more_reviews"] is False
    product = parsers.merge_product("X", chinese, english)
    assert product["title"] == "农夫山泉饮用天然水2.1L*8瓶*2箱/5箱大瓶弱碱性家庭饮用非矿泉水"    # the seller's own text
    assert product["is_title_complete"] is True
    assert product["type"] == "taobao" and product["shop"]["type"] == "taobao"
    assert product["reviews"] == [] and len(product["description_images"]) == 9
    assert product["short_title"] is None and product["review_count"] is None and product["review_tags"] == []
    assert product["shop"]["opened_at"] == "2010-12-16T10:29:42Z"


def test_product_from_the_chinese_page_alone_is_a_partial_answer():
    chinese = parsers.parse_product_page(read("product_zh_tw_taobao_no_review_1103159789155.html"))
    product = parsers.merge_product("X", chinese, None)
    assert product["title"] == "農夫山泉飲用天然水2" and product["is_title_complete"] is False
    assert product["description"] is None and product["description_images"] == []
    assert product["pricing"]["price"] == 89 and product["shop"]["name"] == "優送網"


# ---- pages that are not the page ----------------------------------------------

@pytest.mark.parametrize("fixture", ["home_categories.html", "blocked_punish.html"])
@pytest.mark.parametrize("parser", [parsers.parse_search, parsers.parse_best, parsers.parse_category,
                                    parsers.parse_shop, parsers.parse_product_page])
def test_another_page_is_not_parsed_as_data(parser, fixture):
    with pytest.raises(parsers.NotThePage):
        parser(read(fixture))


def test_the_sign_in_page_has_no_category_list():
    with pytest.raises(parsers.NotThePage):
        parsers.parse_categories(read("blocked_punish.html"))


# ---- products/suggestions -----------------------------------------------------

def test_suggestions_keep_the_site_order_and_the_refinements():
    rows = parsers.parse_suggestions(read_json("suggest_products_nike.json"))
    assert len(rows) == 10 and rows[0]["suggestion"] == "nike板鞋"
    assert rows[0]["refinements"][:3] == ["系带", "透气", "学生"]
    assert all(set(row) == {"suggestion", "refinements"} for row in rows)


@pytest.mark.parametrize("fixture, first", [("suggest_shops.json", "手机壳"), ("suggest_tmall.json", "手机壳")])
def test_shop_and_tmall_suggestions(fixture, first):
    rows = parsers.parse_suggestions(read_json(fixture))
    assert len(rows) == 10 and rows[0] == {"suggestion": first, "refinements": []}


def test_no_suggestions_and_junk():
    assert parsers.parse_suggestions(read_json("suggest_none.json")) == []
    assert parsers.parse_suggestions(None) == [] and parsers.parse_suggestions({"result": [[], [None], 5]}) == []


# ---- value helpers ------------------------------------------------------------

def test_value_helpers():
    assert parsers._link("//img.alicdn.com/a.jpg") == "https://img.alicdn.com/a.jpg"
    assert parsers._link("https://a/b") == "https://a/b" and parsers._link("") is None
    assert parsers._utc("2026.11.03 10:24") == "2026-11-03T02:24:00Z"
    assert parsers._utc("2012-05-28 11:41:20") == "2012-05-28T03:41:20Z"
    assert parsers._utc(None) is None and parsers._utc("soon") is None
    assert parsers._name("***") is None and parsers._name("t**1") == "t**1" and parsers._name(None) is None
    assert parsers._label("特价秒杀") == "特价秒杀" and parsers._label("0") is None and parsers._label(None) is None
    assert parsers._id(72104903) == "72104903" and parsers._id("") is None and parsers._id(None) is None
    assert parsers.product_row(None)["id"] is None and parsers.product_row({})["pricing"]["price"] is None


# ---- refs: links and tokens ---------------------------------------------------

def test_links_per_language():
    assert refs.search_url("手机壳", "zh-CN") == "https://www.taobao.com/list/product/%E6%89%8B%E6%9C%BA%E5%A3%B3.htm"
    assert refs.search_url("机械键盘 87键", "zh-TW") == "https://world.taobao.com/product/%E6%9C%BA%E6%A2%B0%E9%94%AE%E7%9B%98%2087%E9%94%AE.htm"
    assert refs.search_url("Phone  Case", "en") == "https://world.taobao.com/lang/en-us/product/phone-case.htm"
    assert refs.best_url("nike", "zh-TW") == "https://world.taobao.com/product/top-rated/nike.htm"
    assert refs.product_url(TULAS, "en") == f"https://world.taobao.com/lang/en-us/item/{TULAS}.htm"
    assert refs.product_url(TULAS, "zh-CN") == f"https://www.taobao.com/list/item/{TULAS}.htm"
    assert refs.category_url("50064014", "zh-CN") == "https://www.taobao.com/list/category/50064014.htm"
    assert refs.shop_url("72104903", "zh-TW") == "https://world.taobao.com/dianpu/72104903.htm"
    assert refs.product_link(None) is None and refs.taobao_link(None) is None and refs.shop_link(None) is None


def test_price_range_and_property_filters():
    assert refs.price_range(None, None) is None
    assert refs.price_range(10, 20) == "10-20" and refs.price_range(500, None) == "500-"
    assert refs.price_range(None, 99.5) == "0-99.5" and refs.price_range(0.1, 12.345) == "0.1-12.35"
    assert refs.property_filters() is None
    assert refs.property_filters("16374678") == "20000-16374678"
    assert refs.property_filters("16374678", ["28102-30111", "20021-109098", "28102-30111"]) == \
        "20000-16374678,28102-30111,20021-109098"


def test_product_id_is_recognised_by_its_shape():
    assert refs.is_product_id(TULAS) and refs.is_product_id("Y1QrcEVrd3JLNWVjWno4SDJBVHByZz09")
    for junk in ("1078907312106", "notanid", "", None, "SnA2dmxGcWpIZXRWLzJoZ0tCQjdXQT0", "aGVsbG8gd29ybGQgaGVsbG8gd29ybGQ="):
        assert not refs.is_product_id(junk)


def test_review_summary_sentence():
    summary = parsers._review_summary
    assert summary("欢迎来到店，选购雪雾壳，1000+用户购后写下真实评论，其中25人说它价格很低，12人说它按键设计不好。快来") == \
        ("雪雾壳", 1000, [{"name": "价格很低", "count": 25}, {"name": "按键设计不好", "count": 12}])
    assert summary("歡迎來到店，選購農夫山泉...，快來查看更多買家秀") == (None, None, [])
    assert summary("歡迎來到店，選購水，2.5萬+用戶購后寫下真實評論，其中3人說它好喝。")[1:] == (25000, [{"name": "好喝", "count": 3}])
    assert summary("选购水，1.13万+用户购后写下真实评论")[1] == 11300     # not 11299: the float product is rounded
    assert summary(None) == (None, None, []) and summary("Buy a case at Taobao") == (None, None, [])


def test_description_images_skip_the_section_anchors():
    html = ('<p><img class="desc_anchor" id="desc-module-1" src="https://assets.alicdn.com/kissy/1.0.0/build/imglazyload/spaceball.gif">'
            '<img src="https://img.alicdn.com/imgextra/i1/2978217349/O1CN01YUISGC249tpnduu9q_!!2978217349.jpg" width="790">'
            "<img src='//img.alicdn.com/imgextra/i4/a.jpg'></p>")
    assert parsers.description_images(html) == [
        "https://img.alicdn.com/imgextra/i1/2978217349/O1CN01YUISGC249tpnduu9q_!!2978217349.jpg",
        "https://img.alicdn.com/imgextra/i4/a.jpg"]
    assert parsers.description_images(None) == [] and parsers.description_images("<p>text</p>") == []
