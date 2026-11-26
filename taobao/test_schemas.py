"""Offline tests for the /taobao/* request schemas."""
import pytest

from schema_fields import load_query
from taobao import schemas

TULAS = "SnA2dmxGcWpIZXRWLzJoZ0tCQjdXQT09"


def ok(schema, **query):
    data, error = load_query(schema, query)
    assert error is None, error
    return data


def bad(schema, field, **query):
    data, error = load_query(schema, query)
    assert data is None and field in error["errors"], error
    return " ".join(error["errors"][field])


def test_every_field_has_a_description():
    for name in dir(schemas):
        schema = getattr(schemas, name)
        if isinstance(schema, type) and issubclass(schema, schemas.BaseSchema) and schema is not schemas.BaseSchema:
            for field_name, field in schema().fields.items():
                assert field.metadata.get("description"), f"{name}.{field_name}"


def test_an_optional_param_sent_empty_takes_its_default():
    # a form or an automation that sends every field: `sort=&language=` reached the api as None
    assert ok(schemas.SearchSchema, query="x", language="", sort="", min_price="", max_price=" ", brand="",
              filters="") == ok(schemas.SearchSchema, query="x")
    assert ok(schemas.SearchSchema, query="phone case", language="en", sort="")["sort"] == "default"
    assert ok(schemas.BestSchema, query="x", language="") == {"query": "x", "language": "zh-CN"}
    assert ok(schemas.CategoryProductsSchema, category="16", sort="", min_price="", max_price="", language="") == \
        ok(schemas.CategoryProductsSchema, category="16")
    assert ok(schemas.ShopProductsSchema, shop="72104903", sort="", language="") == {
        "shop": "72104903", "sort": "default", "language": "zh-CN"}
    assert ok(schemas.SuggestionsSchema, query="x", type="") == {"query": "x", "type": "products"}
    assert "Must not be empty" in bad(schemas.SearchSchema, "query", query=" ")      # a required one is still refused


# ---- products/search ----------------------------------------------------------

def test_search_defaults():
    assert ok(schemas.SearchSchema, query=" 手机壳 ") == {
        "query": "手机壳", "language": "zh-CN", "sort": "default", "min_price": None, "max_price": None,
        "brand": None, "filters": None}


def test_search_accepts_every_sort_language_and_filter_form():
    for sort in ("default", "sales", "price_low", "price_high", "newest", "seller_rating", "PRICE_LOW"):
        assert ok(schemas.SearchSchema, query="x", sort=sort)["sort"] == sort.lower()
    for given, language in (("zh-cn", "zh-CN"), ("ZH-TW", "zh-TW"), ("en", "en")):
        assert ok(schemas.SearchSchema, query="x", language=given)["language"] == language
    data = ok(schemas.SearchSchema, query="x", min_price="10", max_price="20.5", brand="16374678",
              filters="28102-30111, 20021-109098,28102-30111")
    assert data["min_price"] == 10 and data["max_price"] == 20.5 and data["brand"] == "16374678"
    assert data["filters"] == ["28102-30111", "20021-109098"]
    assert ok(schemas.SearchSchema, query="phone case", language="en", min_price="10")["min_price"] == 10
    assert ok(schemas.SearchSchema, query="x", brand="", filters="")["brand"] is None      # empty = not given


def test_search_rejects_what_the_site_would_ignore():
    assert "Missing data" in bad(schemas.SearchSchema, "query")
    assert "one of" in bad(schemas.SearchSchema, "sort", query="x", sort="cheapest")
    assert "one of" in bad(schemas.SearchSchema, "language", query="x", language="fr")
    assert "brand id" in bad(schemas.SearchSchema, "brand", query="x", brand="TORRAS")
    assert "not a filter id" in bad(schemas.SearchSchema, "filters", query="x", filters="28102-30111,red")
    assert "At most" in bad(schemas.SearchSchema, "filters", query="x", filters=",".join(f"1-{n}" for n in range(11)))
    assert "above max_price" in bad(schemas.SearchSchema, "min_price", query="x", min_price="30", max_price="20")
    bad(schemas.SearchSchema, "min_price", query="x", min_price="-1")
    bad(schemas.SearchSchema, "max_price", query="x", max_price="cheap")
    bad(schemas.SearchSchema, "page", query="x", page="2")                   # the site has no second page


@pytest.mark.parametrize("extra", [{"sort": "price_low"}, {"brand": "16374678"}, {"filters": "28102-30111"}])
def test_english_search_takes_only_a_price_filter(extra):
    field = next(iter(extra))
    assert "English search" in bad(schemas.SearchSchema, field, query="phone case", language="en", **extra)


# ---- products/best, suggestions -----------------------------------------------

def test_best_and_suggestions():
    assert ok(schemas.BestSchema, query="手机壳") == {"query": "手机壳", "language": "zh-CN"}
    assert ok(schemas.BestSchema, query="x", language="zh-tw")["language"] == "zh-TW"
    assert "one of" in bad(schemas.BestSchema, "language", query="x", language="en")
    assert ok(schemas.SuggestionsSchema, query="nike") == {"query": "nike", "type": "products"}
    for kind in ("products", "shops", "tmall"):
        assert ok(schemas.SuggestionsSchema, query="x", type=kind)["type"] == kind
    assert "one of" in bad(schemas.SuggestionsSchema, "type", query="x", type="brands")
    bad(schemas.SuggestionsSchema, "query", query="x" * 101)


# ---- product ------------------------------------------------------------------

@pytest.mark.parametrize("value", [
    TULAS,
    f"https://world.taobao.com/item/{TULAS}.htm",
    f"https://world.taobao.com/item/{TULAS}.htm?spm=a21wu.10013406-tw.taglist-content.1",
    f"https://world.taobao.com/lang/en-us/item/{TULAS}.htm",
    f"https://www.taobao.com/list/item/{TULAS}.htm",
    f"world.taobao.com/item/{TULAS}.htm",
])
def test_product_accepts_the_id_or_any_link_of_it(value):
    assert ok(schemas.ProductSchema, product=value) == {"product": TULAS}


@pytest.mark.parametrize("value, message", [
    ("1078907312106", "numeric id"),
    ("https://item.taobao.com/item.htm?id=1078907312106", "numeric id"),
    ("https://detail.tmall.com/item.htm?id=1078907312106&spm=x", "numeric id"),
    ("https://world.taobao.com/item/1078907312106.htm", "numeric id"),
    ("iphone case", "product id"),
    ("https://www.amazon.com/dp/B0ABCDEFGH", "not a taobao.com link"),
    ("https://world.taobao.com/dianpu/72104903.htm", "not a product link"),
])
def test_product_rejects_what_the_site_cannot_open(value, message):
    assert message in bad(schemas.ProductSchema, "product", product=value)


def test_product_is_required():
    assert "Missing data" in bad(schemas.ProductSchema, "product")
    bad(schemas.ProductSchema, "product", product="")


# ---- category, shop -----------------------------------------------------------

@pytest.mark.parametrize("value", ["50064014", "https://world.taobao.com/category/50064014.htm",
                                   "https://www.taobao.com/list/category/50064014.htm?sort=price-asc"])
def test_category_accepts_the_id_or_a_link(value):
    assert ok(schemas.CategoryProductsSchema, category=value) == {
        "category": "50064014", "sort": "default", "min_price": None, "max_price": None, "language": "zh-CN"}


def test_category_params():
    data = ok(schemas.CategoryProductsSchema, category="16", sort="newest", min_price="5", language="zh-TW")
    assert data["sort"] == "newest" and data["min_price"] == 5 and data["language"] == "zh-TW"
    assert "one of" in bad(schemas.CategoryProductsSchema, "sort", category="16", sort="sales")
    assert "one of" in bad(schemas.CategoryProductsSchema, "language", category="16", language="en")
    assert "category id" in bad(schemas.CategoryProductsSchema, "category", category="water")
    assert "not a category link" in bad(schemas.CategoryProductsSchema, "category",
                                        category="https://world.taobao.com/dianpu/72104903.htm")
    assert ok(schemas.CategoriesListSchema) == {}
    bad(schemas.CategoriesListSchema, "language", language="en")


@pytest.mark.parametrize("value", ["72104903", "https://world.taobao.com/dianpu/72104903.htm",
                                   "https://www.taobao.com/list/dianpu/72104903.htm?sort=new-des",
                                   "https://shop72104903.taobao.com/", "shop72104903.taobao.com/search.htm",
                                   "shop72104903.taobao.com"])
def test_shop_accepts_the_id_or_a_link(value):
    assert ok(schemas.ShopProductsSchema, shop=value) == {"shop": "72104903", "sort": "default", "language": "zh-CN"}


def test_shop_params():
    assert ok(schemas.ShopProductsSchema, shop="72104903", sort="sales")["sort"] == "sales"
    assert "one of" in bad(schemas.ShopProductsSchema, "sort", shop="72104903", sort="price_low")
    assert "shop id" in bad(schemas.ShopProductsSchema, "shop", shop="TORRAS")
    assert "not a taobao.com link" in bad(schemas.ShopProductsSchema, "shop", shop="https://www.jd.com/shop/1")
    assert "not a shop link" in bad(schemas.ShopProductsSchema, "shop", shop="https://world.taobao.com/category/16.htm")
