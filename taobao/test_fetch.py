"""Offline tests for the Taobao transport: what each kind of answer becomes."""
import os

import pytest

from taobao import fetch

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


def read(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as f:
        return f.read()


class Answer:
    def __init__(self, status=200, text="", headers=None):
        self.status_code, self.text, self.headers = status, text, headers or {}


def test_a_real_page_is_returned_as_it_is():
    html = read("category_zh_cn_50064014.html")
    assert fetch.check_page(Answer(200, html), "category 50064014") is html


def test_the_redirect_to_the_home_page_is_not_found():
    home = "https://world.taobao.com/?spm=a21wu.taglist-404-301.1&a=tmg-wormhole-n.62b6b4fe.21773.1&b=a3b5529b"
    with pytest.raises(fetch.TaobaoNotFound, match="shop 999 not found"):
        fetch.check_page(Answer(301, "", {"location": home}), "shop 999")


def test_the_sign_in_page_is_a_block():
    punish = read("blocked_punish.html")
    with pytest.raises(fetch.TaobaoBlocked):
        fetch.check_page(Answer(200, punish, {"bxpunish": "1"}), "product x")
    with pytest.raises(fetch.TaobaoBlocked):                # also without the header
        fetch.check_page(Answer(200, punish), "product x")
    with pytest.raises(fetch.TaobaoBlocked):
        fetch.check_page(Answer(302, "", {"location": "https://login.taobao.com/member/login.jhtml?redirectURL=x"}), "x")


def test_the_english_page_s_api_error_redirect_is_retryable():
    location = ("https://world.taobao.com/item/SnA2dmxGcWpIZXRWLzJoZ0tCQjdXQT09.htm"
                "?spm=a21wu.12321156-en.apiError-302.0")
    with pytest.raises(fetch.TaobaoUpstreamError, match="apiError") as caught:
        fetch.check_page(Answer(302, "", {"location": location}), "product x (en)")
    assert not isinstance(caught.value, fetch.TaobaoNotFound)


def _fake_sessions(monkeypatch, page):
    used = []

    class Session:
        def __init__(self, knob):
            self.knob = knob

        def get(self, url, **kwargs):
            used.append((self.knob, url))
            return Answer(200, read(page))

    monkeypatch.setattr(fetch.config, "TAOBAO_EXIT", "direct")
    monkeypatch.setattr(fetch.config, "TAOBAO_ASIA_EXIT", "tw")
    monkeypatch.setattr(fetch.config, "MAX_RETRIES", 2)
    monkeypatch.setattr(fetch.config, "RETRY_BACKOFF", 0)
    monkeypatch.setattr(fetch.egress, "exit_session", lambda knob, **kw: Session(knob))
    for local in (fetch._local, fetch._asia):
        fetch._drop_session(local)
    yield used
    for local in (fetch._local, fetch._asia):
        fetch._drop_session(local)


@pytest.fixture
def english_page(monkeypatch):
    yield from _fake_sessions(monkeypatch, "product_en_tmall_1078907312106.html")


@pytest.fixture
def brand_page(monkeypatch):
    yield from _fake_sessions(monkeypatch, "search_zh_cn_brand_filter.html")


def test_the_english_product_page_rides_the_asian_exit(english_page):
    fetch.fetch_product("X", "en")
    fetch.fetch_product("X", "zh-CN")
    assert english_page == [("tw", "https://world.taobao.com/lang/en-us/item/X.htm"),
                            ("direct", "https://www.taobao.com/list/item/X.htm")]


def test_a_page_with_a_query_rides_the_asian_exit_and_one_without_the_main_exit(brand_page):
    fetch.fetch_search("手机壳", "zh-CN", pvids="20000-16374678")
    fetch.fetch_search("手机壳", "zh-CN")
    assert [knob for knob, _ in brand_page] == ["tw", "direct"]
    assert brand_page[0][1].endswith("?pvids=20000-16374678")


def test_a_page_that_dropped_its_query_is_retried_then_refused(brand_page):
    # the fixture echoes pvids=20000-16374678 and sort=sales-des, never price-asc
    with pytest.raises(fetch.TaobaoUpstreamError, match="without sort=price-asc"):
        fetch.fetch_search("手机壳", "zh-CN", sort="price-asc")
    assert len(brand_page) == 2                             # one retry, on a fresh session


def test_check_echo():
    brand = read("search_zh_cn_brand_filter.html")
    fetch.check_echo(brand, "search", {"pvids": "20000-16374678", "sort": None, "priceRange": None})
    fetch.check_echo(brand, "search", None)
    with pytest.raises(fetch.TaobaoUpstreamError, match="priceRange"):
        fetch.check_echo(brand, "search", {"priceRange": "10-20"})
    with pytest.raises(fetch.TaobaoUpstreamError, match="sort=price-asc"):
        fetch.check_echo(read("category_zh_cn_50064014.html"), "category", {"sort": "price-asc"})
    fetch.check_echo(read("search_zh_cn_price_low.html"), "search", {"sort": "price-asc"})


@pytest.mark.parametrize("answer, error", [
    (Answer(302, "", {"location": "https://my.world.taobao.com/lang/ms-my/item/x.htm"}), fetch.TaobaoUpstreamError),
    (Answer(200, "<html><body>maintenance</body></html>"), fetch.TaobaoUpstreamError),
    (Answer(500, "oops"), fetch.TaobaoUpstreamError),
    (Answer(429, ""), fetch.TaobaoBlocked),
    (Answer(403, ""), fetch.TaobaoBlocked),
    (Answer(404, ""), fetch.TaobaoNotFound),
    (Answer(400, "bad"), fetch.TaobaoBadRequest),
])
def test_other_answers(answer, error):
    with pytest.raises(error):
        fetch.check_page(answer, "page")


def test_blocks_are_retryable_and_missing_records_are_not():
    assert issubclass(fetch.TaobaoBlocked, fetch.TaobaoUpstreamError)
    assert not issubclass(fetch.TaobaoNotFound, fetch.TaobaoUpstreamError)
    assert not issubclass(fetch.TaobaoBadRequest, fetch.TaobaoUpstreamError)


def test_query_keeps_the_comma_the_site_needs():
    url = "https://www.taobao.com/list/product/x.htm"
    assert fetch.with_query(url, {"sort": None, "pvids": None, "priceRange": ""}) == url
    assert fetch.with_query(url, {"sort": "price-asc", "pvids": "20000-1,28102-30111", "priceRange": "10-20"}) == \
        url + "?sort=price-asc&pvids=20000-1,28102-30111&priceRange=10-20"


def test_page_headers_leave_the_browser_s_own_headers_to_the_session():
    for name in ("user-agent", "accept-language", "accept-encoding", "cookie", "sec-ch-ua"):
        assert name not in fetch.PAGE_HEADERS and name not in fetch.SUGGEST_HEADERS
