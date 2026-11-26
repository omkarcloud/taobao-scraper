"""Offline tests for taobao/api.py: what a page that is not the one asked for
becomes. The fetch calls are faked with the fixtures; nothing reaches the network.

    python -m pytest taobao/test_api.py -q
"""
import pytest

from taobao import api, fetch
from taobao.test_parsers import TULAS, read


@pytest.fixture(autouse=True)
def no_cache(monkeypatch):
    """Every call builds its answer (the response cache is off)."""
    monkeypatch.setattr(api, "cached_call", lambda namespace, params, fn, ttl: fn(**params))


@pytest.mark.parametrize("fetcher, call", [
    ("fetch_search", lambda: api.products_search(query="x", language="zh-CN", sort="default", min_price=None,
                                                 max_price=None, brand=None, filters=None)),
    ("fetch_best", lambda: api.products_best(query="x", language="zh-CN")),
    ("fetch_category", lambda: api.categories_products(category="16", sort="default", min_price=None,
                                                       max_price=None, language="zh-CN")),
    ("fetch_shop", lambda: api.shops_products(shop="72104903", sort="default", language="zh-CN")),
])
def test_another_page_in_place_of_a_list_is_an_upstream_failure(monkeypatch, fetcher, call):
    # the home page passes fetch.check_page; a bare ValueError would be answered as a 400
    monkeypatch.setattr(fetch, fetcher, lambda *args, **kwargs: read("home_categories.html"))
    with pytest.raises(fetch.TaobaoUpstreamError, match="data in the page"):
        call()


def test_a_home_page_without_the_category_list_is_an_upstream_failure(monkeypatch):
    monkeypatch.setattr(fetch, "fetch_home", lambda: read("search_zh_cn_phone_case.html"))
    with pytest.raises(fetch.TaobaoUpstreamError, match="no category list"):
        api.categories_list()


def test_another_page_in_place_of_a_product_is_not_found(monkeypatch):
    monkeypatch.setattr(fetch, "fetch_product", lambda product, language: read("home_categories.html"))
    with pytest.raises(fetch.TaobaoNotFound):
        api.product_details(product=TULAS)


def test_lists_are_built_from_the_page(monkeypatch):
    monkeypatch.setattr(fetch, "fetch_shop", lambda shop, language, sort=None: read("shop_zh_cn_72104903.html"))
    result = api.shops_products(shop="72104903", sort="default", language="zh-CN")
    assert result["shop"]["id"] == "72104903" and result["count"] == 60 and result["total_count"] == 171
    monkeypatch.setattr(fetch, "fetch_home", lambda: read("home_categories.html"))
    assert api.categories_list()["count"] == 107
