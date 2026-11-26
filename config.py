"""Configuration for the Taobao Scraper. Everything can be set with an environment
variable; the defaults work out of the box.

    PORT           port the API listens on (default 8000)
    TAOBAO_PROXY   proxy URL for every request, e.g. http://user:pass@host:port
                   (default: none, requests go out from your own connection)

From Asia or Australia, your own connection gets everything. Anywhere else, set
TAOBAO_PROXY to a residential proxy in Taiwan, or sorts, price ranges, filters
and full product details may not come through.

Everything else below is a plain constant with a working default.
"""
import os

PORT = int(os.environ.get("PORT", "8000"))

TAOBAO_PROXY = os.environ.get("TAOBAO_PROXY") or None


# ---- what the code reads off config: defaults for a direct run ----
MAX_RETRIES = 3
RETRY_BACKOFF = 2
TAOBAO_ASIA_EXIT = TAOBAO_PROXY  # sorted / filtered pages and the English product page: the same proxy
TAOBAO_EXIT = TAOBAO_PROXY      # the exit every session leaves through: your proxy, or direct
