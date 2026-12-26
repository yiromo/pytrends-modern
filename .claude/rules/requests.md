---
paths:
  - "pytrends_modern/request*.py"
  - "pytrends_modern/_browser*.py"
  - "pytrends_modern/_flow.py"
  - "pytrends_modern/_http.py"
  - "pytrends_modern/_signin.py"
  - "pytrends_modern/_svg.py"
  - "pytrends_modern/utils.py"
  - "pytrends_modern/browser_config*.py"
  - "pytrends_modern/camoufox_setup.py"
---

# Request handling

## JSONP and browser cache

Responses start with `)]}'` in several variants (`)]}',\n`, `)]}',`, `)]}'\n`, `)]}'`). Strip it only with `utils.strip_jsonp_prefix()`. A body the helper cannot turn into JSON fails **silently** in `_store_response` (it swallows exceptions) and shows up as an empty cache — this was the 0.2.10 bug. Add new variants to the helper, not inline.

The browser cache is tagged with the navigation that filled it (`self._browser_cache_key`). The tag must contain every parameter that changes the URL, otherwise a call returns data of another query. Keep analysis and keyword captures under separate tags.

Wait with `page.wait_for_timeout`: in sync Playwright, `time.sleep` blocks event dispatch, so response handlers never fire during a plain sleep.

When the cache stays empty after a re-navigation, `interest_over_time()` can fall back to the rendered SVG. The resulting 0–100 values are approximate.

## Sync and async behavior

Browser and sign-in logic is written once as a flow: a generator that yields the result of every Playwright call. `TrendReq` runs flows with `run_sync`, `AsyncTrendReq` with `run_async`. Inside a flow, `yield` each Playwright method call and use `yield from` for another flow. A missing `yield` works in sync mode and breaks only async, so test both (`tests/test_browser.py` is parametrized for that).

In browser mode every request must go through the browser context (`_fetch_text`), otherwise it bypasses the browser proxy.

## Browser configuration

A new `BrowserConfig` field takes effect only after it is added to `BrowserSession._launch_options`.
