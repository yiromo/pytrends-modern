# pytrends-modern

Modern Google Trends API — HTTP API, RSS feeds, Camoufox browser automation, and CSV exports in one library.

[![Python 3.8+](https://img.shields.io/badge/python-3.8+-blue.svg)](https://www.python.org/downloads/)
[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-red.svg)](https://github.com/yiromo/pytrends-modern/blob/main/LICENSE)

## Features

- **Full Google Trends API** — interest over time, by region, related topics/queries, suggestions
- **RSS Feed** — fast real-time trending data with images and news articles
- **Camoufox Browser Mode** — use a temporary browser or a saved Google session
- **Auto Google Sign-In** — optional automated login with manual verification when Google requires it
- **Async Support** — `AsyncTrendReq` with async Camoufox browser
- **Trending Now** — download CSV files or read them into pandas with Camoufox
- **CLI** — command-line interface with Rich table output
- **Retry & Proxy Rotation** — exponential backoff, multi-proxy support, user-agent rotation

## Installation

```bash
pip install pytrends-modern

# Optional extras
pip install "pytrends-modern[browser]"  # Camoufox browser mode
python -m camoufox fetch
pip install "pytrends-modern[cli]"      # CLI with Rich output
pip install "pytrends-modern[export]"
pip install "pytrends-modern[all]"      # browser + cli + export
```

From 0.3.1, Python 3.8 installs pin compatible `lxml` and macOS `pyobjc-core` versions automatically, so `pip install "pytrends-modern[browser]"` needs no manual pins.

## Quick Start

### HTTP API (Standard Mode)

```python
from pytrends_modern import TrendReq

pytrends = TrendReq(hl='en-US', tz=360)
pytrends.build_payload(
    kw_list=['Python', 'JavaScript'],
    timeframe='today 12-m',
    geo='US',
)

interest_df = pytrends.interest_over_time()
region_df = pytrends.interest_by_region()
related = pytrends.related_queries()
```

### RSS Feed

```python
from pytrends_modern import TrendsRSS

rss = TrendsRSS()
trends = rss.get_trends(geo='US')

for trend in trends:
    print(f"{trend['title']}: {trend['traffic']} traffic")
    for article in trend.get('articles', []):
        print(f"  - {article['title']} ({article['source']})")
```

### Browser Mode (Camoufox)

For a temporary browser without a saved login, set `persistent_context=False`.

```python
from pytrends_modern import TrendReq, BrowserConfig

config = BrowserConfig(headless=True, persistent_context=False)
with TrendReq(browser_config=config) as pytrends:
    pytrends.build_payload(['Python'], timeframe='today 12-m', geo='US')
    df = pytrends.interest_over_time()
```

The `with` block closes the browser. Without it, call `pytrends.close()` when you are done.

With the default `persistent_context=True`, browser mode raises `BrowserError` until a profile exists, unless `google_sign_in=True` is set. To reuse a Google session, set up a persistent profile once as shown below.

```python
from pytrends_modern import TrendReq, BrowserConfig
from pytrends_modern.camoufox_setup import setup_profile

# One-time: open browser and log in to Google (saves profile)
setup_profile()

# After setup: use browser mode normally
config = BrowserConfig(headless=False)
pytrends = TrendReq(browser_config=config)
pytrends.kw_list = ['Python']
df = pytrends.interest_over_time()
pytrends.close()
```

**Limitations:** 1 keyword, 1 location and 1 timeframe per request. Without `build_payload()`, or when it gets no `timeframe`, the client uses `BrowserConfig.timeframe`.

In browser mode, suggestions, categories and the RSS methods also go through the browser session, including its proxy.

> **Note:** Keyword searches use the classic Explore page (`&legacy`). Google may return empty topic lists even when related queries are available.

> **SVG Fallback:** When Google returns 429/500 errors and the API network responses are empty, `interest_over_time()` automatically falls back to scraping the SVG chart rendered in the browser. This extracts approximate values (0–100) from the chart's path coordinates, so data may be slightly less precise than the API response but still usable.

### Trending Analysis (Browser Mode)

Get trending topics and queries for any region, language, and Google property — **without specifying a keyword**. Navigates to the Explore page and captures the analysis data.

```python
from pytrends_modern import TrendReq, BrowserConfig

config = BrowserConfig(headless=False)
pytrends = TrendReq(browser_config=config)

# Get both topics + queries in one navigation (recommended)
result = pytrends.trending_analysis_merged(
    timeframe='now 7-d', geo='RU', hl='ru', gprop='youtube'
)
print(result['topics']['top'])   # trending topics
print(result['queries']['top'])  # trending queries

# Or call individually
topics = pytrends.trending_analysis_topics(
    timeframe='today 1-m', geo='KZ', hl='en'
)
queries = pytrends.trending_analysis_queries(
    timeframe='today 1-m', gprop='youtube'
)
```

**Parameters:** `timeframe` (e.g. `'now 7-d'`, `'today 1-m'`), `geo` (e.g. `'RU'`, `'KZ'`, empty=worldwide), `hl` (e.g. `'en'`, `'ru'`), `gprop` (e.g. `''`, `'youtube'`, `'news'`).

Captured responses are cached per parameter set: repeated calls with the same arguments reuse the last page load, and changing the keyword, location, timeframe or any other parameter triggers a fresh navigation.

### Auto Google Sign-In

Attempt the Google login flow automatically. Google may still ask for extra verification such as a CAPTCHA or 2-step prompt, in which case sign-in raises an error. Password is read from `BrowserConfig(google_password=...)` or the `GOOGLE_ACC_PASSWORD` environment variable. Email is only needed when the profile has lost its remembered account and Google shows the email ("identifier") page instead of the account chooser — read from `BrowserConfig(google_email=...)` or `GOOGLE_ACC_EMAIL`.

```python
from pytrends_modern import TrendReq, BrowserConfig

config = BrowserConfig(
    google_sign_in=True,
    # google_password="...",           # or set GOOGLE_ACC_PASSWORD env var
    # google_email="...",              # or set GOOGLE_ACC_EMAIL env var
)
pytrends = TrendReq(browser_config=config)  # auto sign-in on first use
pytrends.kw_list = ['Python']
df = pytrends.interest_over_time()
```

Or run from the command line:

```bash
GOOGLE_ACC_PASSWORD="your_password" python -m pytrends_modern.camoufox_setup auto-signin
GOOGLE_ACC_PASSWORD="..." GOOGLE_ACC_EMAIL="user@example.com" python -m pytrends_modern.camoufox_setup auto-signin --headless
```

If your session expires mid-run, auto sign-in detects the "Sign in" button and tries to re-authenticate. In `--headless` mode the command fails fast instead of waiting for a manual login.

### Camoufox CSV export

Download the Trending Now CSV for a specific time window. The number of rows varies by country and time.

```python
from pytrends_modern import TrendsScraper

with TrendsScraper(headless=True, download_dir="exports") as scraper:
    df = scraper.today_searches(geo="KZ")
    path = scraper.realtime_trending_searches(geo="US", return_df=False)
```

Use the `browser` extra for CSV exports. The scraper uses a fresh page for each download and reuses the browser until you close it. With `return_df=False`, pass `download_dir` to keep the file after closing. Otherwise the scraper cleans up its temporary directory.

### CLI

```bash
pytrends-modern interest -k "Python,JavaScript" -t "today 12-m"
pytrends-modern region -k "Python" -g "US"
pytrends-modern rss -g US --format json -o trends.json
pytrends-modern suggest -k "python"
pytrends-modern trending -c united_states
```

Data goes to stdout and status messages go to stderr, so `--format json` and `--format csv` can be piped.

## API Reference

### TrendReq

```python
TrendReq(
    hl='en-US',              # Language
    tz=360,                  # Timezone offset in minutes
    geo='',                  # Default location for build_payload (e.g., 'US', 'US-CA')
    timeout=(10, 25),        # (connect, read) timeouts
    proxies=None,            # List[str] or Dict[str, str]
    retries=3,               # Retry attempts
    backoff_factor=0.3,      # Exponential backoff multiplier
    rotate_user_agent=True,  # Pick a random user agent for the client
    requests_args=None,      # Extra kwargs for requests (e.g. {'verify': False, 'timeout': 30})
    browser_config=None,     # BrowserConfig for Camoufox mode
)
```

**Methods:**

| Method | Description |
|--------|-------------|
| `build_payload(kw_list, cat, timeframe, geo, gprop)` | Set up query (max 5 keywords). `geo=''` means worldwide, no `geo` uses the client default |
| `interest_over_time()` | Historical search interest DataFrame |
| `interest_by_region(resolution, inc_low_vol, inc_geo_code)` | Geographic distribution for a single location |
| `related_topics()` | Related topics dict |
| `related_queries()` | Related queries dict |
| `trending_searches(pn)` | Trending searches by country |
| `today_searches(pn)` | Current RSS titles as a Series |
| `realtime_trending_searches(pn, cat, count)` | Current RSS titles as a DataFrame |
| `top_charts(date, hl, tz, geo)` | Top charts for a year. Google removed the endpoint, so it raises `ResponseError` (HTTP 404) |
| `suggestions(keyword)` | Keyword autocomplete suggestions |
| `categories()` | Available category list |
| `close()` | Close the browser in browser mode, also called by `with` |

The three trending methods use the current Google Trends RSS feed. It usually contains about ten items. `today_searches` returns a snapshot and can include trends that started before today. `realtime_trending_searches` accepts only `cat="all"`. The result has a single `title` column because RSS omits entity names. For a 24-hour export, use `TrendsScraper.today_searches`.

**Timeframes:** `now 1-H`, `now 4-H`, `now 1-d`, `now 7-d`, `today 1-m`, `today 3-m`, `today 12-m`, `today 5-y`, `all`, or `YYYY-MM-DD YYYY-MM-DD`.

### BrowserConfig

```python
from pytrends_modern import BrowserConfig

config = BrowserConfig(
    headless=False,           # bool or "virtual" (Xvfb for Docker)
    proxy_server=None,        # e.g., 'http://proxy.com:8080'
    proxy_username=None,
    proxy_password=None,
    user_data_dir=None,       # default: ~/.config/camoufox-pytrends-profile
    humanize=True,            # human-like cursor movement
    os='linux',               # fingerprint OS: 'windows', 'macos', 'linux'
    geoip=True,               # auto-detect geo from proxy IP
    min_delay=2.0,            # min delay between requests (seconds)
    max_delay=5.0,            # max delay between requests
    persistent_context=True,  # keep profile between sessions
    timeframe='today 1-m',    # used when build_payload() gets no timeframe
    youtube=False,            # search YouTube when build_payload() gets no gprop
    google_sign_in=False,     # auto sign-in if session expired
    google_password=None,     # or set GOOGLE_ACC_PASSWORD env var
    google_email=None,        # or set GOOGLE_ACC_EMAIL env var (identifier-page fallback)
    firefox_user_prefs=None,  # e.g. BrowserConfig.DOCKER_GPU_PREFS to disable GPU in Docker/CI
)
```

Set `persistent_context=False` to launch a fresh, profile-less browser each time (no saved login required).

### AsyncTrendReq

Use `AsyncTrendReq` inside `async with`. The methods `await pytrends.suggestions("Python")` and `await pytrends.realtime_trending_searches(pn="KZ")` use the active browser session.

```python
import asyncio
from pytrends_modern import AsyncTrendReq, BrowserConfig

async def main():
    config = BrowserConfig(headless=True, persistent_context=False)
    async with AsyncTrendReq(browser_config=config) as pytrends:
        pytrends.kw_list = ['Python']
        df = await pytrends.interest_over_time()
        print(df.head())

asyncio.run(main())
```

### TrendsRSS

```python
from pytrends_modern import TrendsRSS

rss = TrendsRSS(timeout=10)
trends = rss.get_trends(
    geo='US',                         # country or US state code
    output_format='dict',             # 'dict', 'json', 'csv', 'dataframe'
    include_images=True,
    include_articles=True,
    max_articles_per_trend=5,
)
```

### TrendsScraper

```python
from pytrends_modern import TrendsScraper

with TrendsScraper(headless=True) as scraper:
    df = scraper.trending_searches(geo='US', hours=24, category='all')
```

## Profile Management (CLI)

```bash
python -m pytrends_modern.camoufox_setup              # interactive setup
python -m pytrends_modern.camoufox_setup status        # check profile status
python -m pytrends_modern.camoufox_setup test          # test saved profile
python -m pytrends_modern.camoufox_setup clean         # clean cache/junk
python -m pytrends_modern.camoufox_setup export [path]
python -m pytrends_modern.camoufox_setup import_profile <path>  # import profile
python -m pytrends_modern.camoufox_setup auto-signin [--email user@example.com] [--headless]  # auto sign-in with password
```

An exported profile contains your Google session, so only your user can read the file. Keep it out of Docker images and version control.

## Proxy Support

```python
# List of proxies (next proxy after every request, including failed ones)
pytrends = TrendReq(proxies=['https://proxy1:8080', 'https://proxy2:8080'])

# Dict format
pytrends = TrendReq(proxies={'https': 'https://proxy.com:8080'})

# Browser mode with proxy
config = BrowserConfig(proxy_server='http://proxy.com:8080', proxy_username='user', proxy_password='pass')
```

## Anti-Rate-Limiting (Browser Mode)

Longer delays and a signed-in session make rate limits less likely. Google can still answer with HTTP 429, and then data methods raise `ResponseError` or `TooManyRequestsError`. Wait or change the proxy before you retry.

```python
import random
from pytrends_modern import TrendReq, BrowserConfig

config = BrowserConfig(
    headless=False,
    min_delay=3.0,
    max_delay=7.0,
    os=random.choice(['windows', 'macos', 'linux']),
    humanize=True,
    google_sign_in=True,  # auto re-login if session expires
)
pytrends = TrendReq(browser_config=config)
```

## Testing

```bash
pytest                                    # unit tests
pytest --integration                      # include live API tests
pytest --no-cov
```

## License

[MIT + NO CLAUDE (MITNC-1.0)](https://github.com/yiromo/pytrends-modern/blob/main/LICENSE) permits commercial use and excludes Anthropic and the other parties defined in Section 2. Third-party code retains its original licenses.

PyPI releases through 0.2.13 were published under MIT.

## Credits

- [pytrends](https://github.com/GeneralMills/pytrends) — original Google Trends API
- [trendspyg](https://github.com/flack0x/trendspyg) — RSS feed support and CSV export approach

## Disclaimer

This is an unofficial library and is not affiliated with or endorsed by Google. Use responsibly and in accordance with Google's Terms of Service.
