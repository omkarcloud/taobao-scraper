"""Taobao transport: plain curl_cffi with browser-impersonated TLS. No
browser, no cookies, no token.

Only Taobao's visitor site is open to a signed-out visitor (refs.py): its
pages are server-rendered and carry their data in the page
(`window.__ICE_APP_CONTEXT__`, parsers.py). Every call is one GET, sent with
the headers a browser sends for a page it navigates to.

Surfaces (refs.py builds the links):

  * SEARCH    /product/<keyword>.htm        ?sort= &pvids= &priceRange=
  * BEST      /product/top-rated/<keyword>.htm
  * PRODUCT   /item/<id>.htm                (and /lang/en-us/item/<id>.htm)
  * CATEGORY  /category/<id>.htm            ?sort= &priceRange=
  * SHOP      /dianpu/<id>.htm              ?sort=
  * HOME      https://world.taobao.com/     (the category list)
  * SUGGEST   https://suggest.taobao.com/sug?code=utf-8&k=1&area=&q=   (JSON)

What the site answers, and what this module makes of it:

  * A record that does not exist, a keyword with no result and any page past
    the first are all answered the same way: HTTP 301 to the home page, the
    link carrying `spm=a21wu.taglist-404-301`. Redirects are therefore not
    followed, and that link is TaobaoNotFound.
  * Taobao's North American cache edges serve a page by its path alone: they
    drop the query string (every sort, price range and filter) and answer the
    English product page with HTTP 302 to the Chinese page, the link carrying
    `apiError-302` (the server's own IP, 2026-11-26). So a page whose link
    carries a query, and the English product page, ride an exit the Asian
    edges serve (config.TAOBAO_ASIA_EXIT), and every page is checked to echo
    the sort, price range and filters it was asked for (`pageData`): one that
    does not, and the apiError redirect, are TaobaoUpstreamError, so the retry
    leaves from a fresh exit.
  * An address the site distrusts gets HTTP 200 with the header `bxpunish: 1`,
    the cookie `x5secdata` and a small page that sends the visitor to sign in.
    That is TaobaoBlocked. It sticks to the address for minutes, so the
    session is dropped and the retry leaves from a fresh exit when the exit
    knob names a pool (config.TAOBAO_EXIT; on the server's own address the
    retry is the same address after the pause).

Failure taxonomy (scraper_errors, mapped to HTTP by route_glue):
  TaobaoUpstreamError  transport failure / 5xx / an unexpected redirect  — retryable
  TaobaoBlocked        the sign-in page, 403 / 429                       — retryable
  TaobaoBadRequest     upstream 400                                      — never retried
  TaobaoNotFound       the 301 to the home page, 404                     — never retried
"""
import os
import sys
import threading
from urllib.parse import quote

# Allow direct execution (python taobao/fetch.py): flat imports resolve
# like under the server. Idempotent when imported normally.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
import egress
from scraper_errors import BadRequest, Blocked, NotFound, UpstreamError
from scraper_utils import responses, retry, sessions
from scraper_utils.pages import ice_app_context
from taobao import refs

IMPERSONATE = "chrome"
PAGE_TIMEOUT = 30        # the largest page (best, 250 KB) arrives in under 3 s
SUGGEST_TIMEOUT = 15

# A page, as Chrome asks for one it navigates to (the visitor site's own
# request, captured 2026-11-24). user-agent, the sec-ch-ua hints,
# accept-language and accept-encoding are the session's own.
PAGE_HEADERS = {
    "accept": ("text/html,application/xhtml+xml,application/xml;q=0.9,image/jxl,image/avif,"
               "image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7"),
    "priority": "u=0, i",
    "sec-fetch-dest": "document",
    "sec-fetch-mode": "navigate",
    "sec-fetch-site": "none",
    "sec-fetch-user": "?1",
    "upgrade-insecure-requests": "1",
}
# The search box's suggestion service.
SUGGEST_HEADERS = {
    "accept": "*/*",
    "referer": refs.WORLD + "/",
}

NOT_FOUND_MARK = "taglist-404-301"                   # in the Location of the 301
API_ERROR_MARK = "apiError"                          # in the Location of the English page's 302
PUNISH_HEADER = "bxpunish"
PUNISH_MARKS = ("_____tmd_____", "x5secdata")        # in the body of the sign-in page
DATA_MARK = "__ICE_APP_CONTEXT__"                    # every real page carries it


class TaobaoUpstreamError(UpstreamError):
    """Transport failure, 5xx or an answer that is not the page — retryable."""


class TaobaoBlocked(TaobaoUpstreamError, Blocked):
    """The sign-in page in place of the page asked for, 403 / 429 — retryable."""


class TaobaoBadRequest(BadRequest):
    """Upstream 400 — never retried."""


class TaobaoNotFound(NotFound):
    """The record, the keyword's results or the page does not exist — never retried."""


# One session per worker thread and exit: a curl handle must not be shared
# across threads, and these GETs carry no state. `_local` rides
# config.TAOBAO_EXIT, `_asia` config.TAOBAO_ASIA_EXIT.
_local = threading.local()
_asia = threading.local()


def _session(local=_local):
    knob = config.TAOBAO_ASIA_EXIT if local is _asia else config.TAOBAO_EXIT
    return sessions.thread_session(local, lambda: egress.exit_session(knob, impersonate=IMPERSONATE))


def _drop_session(local=_local):
    """Close the thread's session, so a refused exit or a poisoned connection dies."""
    sessions.drop(local)


def _retrying(fn, local=_local):
    """Run fn() under the shared retry policy (TaobaoUpstreamError only;
    NotFound / BadRequest surface at once)."""
    return retry.run(fn, config, TaobaoUpstreamError, lambda e: _drop_session(local))


def _classify(resp, label):
    """Map an HTTP response to the error taxonomy; return the body text."""
    return responses.classify(resp, label, TaobaoNotFound, TaobaoBadRequest,
                              TaobaoBlocked, TaobaoUpstreamError)


def page_request(url, english=False):
    """The session a page rides: the Asian exit for a link with a query and for
    the English product page, else the main exit."""
    return _asia if english or "?" in url else _local


def check_echo(text, label, expect):
    """Raise TaobaoUpstreamError unless the page says it applied every param of
    `expect` ({"sort": "price-asc", "priceRange": "10-20", "pvids": "…"};
    params left None are not checked). An edge that drops the query string
    answers the page without them, `sort` then reading the page's default."""
    asked = {name: value for name, value in (expect or {}).items() if value}
    if not asked:
        return
    loaders = ((ice_app_context(text) or {}).get("loaderData") or {}).values()
    echoed = next(((v.get("data") or {}).get("pageData") for v in loaders if isinstance(v, dict)), None) or {}
    for name, value in asked.items():
        got = echoed.get(name)
        if not got or (name == "sort" and got != value):
            raise TaobaoUpstreamError(f"{label} came back without {name}={value} (the query was dropped)")


def with_query(url, params):
    """`url` with the params that have a value. A comma stays a comma: the
    site reads `pvids=a,b` and ignores `pvids=a%2Cb`."""
    pairs = [f"{name}={quote(str(value), safe=',-')}"
             for name, value in params.items() if value not in (None, "")]
    return url + ("?" + "&".join(pairs) if pairs else "")


def looks_punished(headers, text):
    """True for the page that sends a distrusted address to sign in."""
    if (headers or {}).get(PUNISH_HEADER):
        return True
    return any(mark in (text or "")[:20000] for mark in PUNISH_MARKS)


def check_page(resp, label):
    """One page response -> its HTML, or the site's error for it."""
    status = resp.status_code
    if status in (301, 302, 303, 307, 308):
        location = resp.headers.get("location") or ""
        if NOT_FOUND_MARK in location:
            raise TaobaoNotFound(f"{label} not found")
        if API_ERROR_MARK in location:
            raise TaobaoUpstreamError(f"{label} was not served to this address (apiError redirect)")
        if "login." in location:
            raise TaobaoBlocked(f"sent to sign in for {label}")
        raise TaobaoUpstreamError(f"HTTP {status} to {location[:120]} for {label}")
    text = _classify(resp, label)
    if looks_punished(resp.headers, text):
        raise TaobaoBlocked(f"sign-in page in place of {label}")
    if DATA_MARK not in text:
        raise TaobaoUpstreamError(f"no page data in the answer for {label} ({len(text)} characters)")
    return text


def _get_page(url, label, english=False, expect=None):
    local = page_request(url, english)

    def once():
        try:
            resp = _session(local).get(url, headers=PAGE_HEADERS, timeout=PAGE_TIMEOUT,
                                       allow_redirects=False)
        except Exception as e:
            raise TaobaoUpstreamError(f"request failed: {type(e).__name__}: {e}")
        text = check_page(resp, label)
        check_echo(text, label, expect)
        return text
    return _retrying(once, local)


def fetch_search(query, language, sort=None, pvids=None, price_range=None):
    """The search page HTML: 20 products, the total, the brand and property filters."""
    params = {"sort": sort, "pvids": pvids, "priceRange": price_range}
    return _get_page(with_query(refs.search_url(query, language), params), f"search {query!r}", expect=params)


def fetch_best(query, language):
    """The top-rated page HTML of a keyword: 45 products, 5 of them with
    reviews and questions."""
    return _get_page(refs.best_url(query, language), f"best products for {query!r}")


def fetch_product(product_id, language):
    """The product page HTML in one language. The English page rides the Asian
    exit (config.TAOBAO_ASIA_EXIT)."""
    return _get_page(refs.product_url(product_id, language), f"product {product_id} ({language})",
                     english=language == "en")


def fetch_category(category_id, language, sort=None, price_range=None):
    """The category page HTML: 20 products and the total."""
    params = {"sort": sort, "priceRange": price_range}
    return _get_page(with_query(refs.category_url(category_id, language), params), f"category {category_id}",
                     expect=params)


def fetch_shop(shop_id, language, sort=None):
    """The shop page HTML: the shop block and up to 60 products."""
    params = {"sort": sort}
    return _get_page(with_query(refs.shop_url(shop_id, language), params), f"shop {shop_id}", expect=params)


def fetch_home():
    """The visitor site's home page HTML (it lists the categories)."""
    return _get_page(refs.WORLD + "/", "home page")


def fetch_suggestions(query, area):
    """The suggestion service's JSON for a typed text: {"result": [[text, …], …], …}."""
    def once():
        try:
            resp = _session().get(refs.SUGGEST, params={"code": "utf-8", "k": "1", "area": area, "q": query},
                                  headers=SUGGEST_HEADERS, timeout=SUGGEST_TIMEOUT)
        except Exception as e:
            raise TaobaoUpstreamError(f"request failed: {type(e).__name__}: {e}")
        text = _classify(resp, "suggestions")
        try:
            payload = resp.json()
        except Exception:
            raise TaobaoBlocked(f"non-JSON suggestions answer: {text[:120]}")
        if not isinstance(payload, dict) or not isinstance(payload.get("result"), list):
            raise TaobaoUpstreamError(f"unexpected suggestions answer: {text[:120]}")
        return payload
    return _retrying(once)
