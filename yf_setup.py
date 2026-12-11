"""Point yfinance's timezone/cookie cache at a project folder.
The default per-user SQLite cache can get corrupted ('database disk image is malformed')."""
import os

CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".cache", "yfinance")


def yf():
    import tempfile
    import yfinance
    cache = CACHE
    try:
        os.makedirs(cache, exist_ok=True)
        open(os.path.join(cache, ".w"), "a").close()
    except OSError:                                   # read-only deploy: use the temp folder instead
        cache = os.path.join(tempfile.gettempdir(), "yfinance")
        os.makedirs(cache, exist_ok=True)
    yfinance.set_tz_cache_location(cache)
    return yfinance
