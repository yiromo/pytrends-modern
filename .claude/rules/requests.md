---
paths:
  - "pytrends_modern/request*.py"
  - "pytrends_modern/utils.py"
  - "pytrends_modern/browser_config*.py"
  - "pytrends_modern/camoufox_setup.py"
---

# Request handling

## JSONP and browser cache

Responses start with `)]}'` in several variants (`)]}',\n`, `)]}',`, `)]}'\n`, `)]}'`). Both backends strip it with the single `utils.strip_jsonp_prefix()` helper (regex `^\)\]\}',?\s*`, str or bytes): the HTTP path in `_get_data()`, the browser path in `_handle_network_response` of `request.py` *and* `request_async.py`. A body the helper cannot turn into JSON fails **silently** in the browser handler (it swallows exceptions) and shows up as an empty cache — this was the 0.2.10 bug. Add new variants to the helper, not inline.

The browser cache is tagged with the navigation that filled it (`self._browser_cache_key`: `("explore", keyword)` or `("analysis", timeframe, geo, hl, gprop)`); data methods re-navigate when the tag does not match (`_browser_cache_valid`). Capture methods wait for the expected keys with `_wait_for_cached_keys()` (polling via `page.wait_for_timeout` — in sync Playwright, `time.sleep` blocks event dispatch, so response handlers never fire during a plain sleep).

When the cache stays empty after a re-navigation, `interest_over_time()` can fall back to the rendered SVG. The resulting 0–100 values are approximate.
The analysis capture uses its own timeframe, geo, language and property. Keep its cache separate from keyword captures.

## Sync and async behavior

`request_async.py` re-implements the whole browser flow with `camoufox.async_api`, but reuses the sync parsers by calling the unbound methods with its own instance: `TrendReq._parse_multiline_response(self, data)`. That works only because both classes expose the same attribute names (`kw_list`, `browser_responses_cache`, `browser_config`, `browser_page`). **Any browser-mode change in `request.py` must be mirrored in `request_async.py`**, and any parser change must not start relying on HTTP-only attributes. Async suggestions and RSS use the active browser context’s request client.

`camoufox_setup.py` duplicates the same way: sync helpers (`_find_sign_in_button`, `_fill_password`, …) and `_a`-prefixed async twins (`_afind_sign_in_button`, …) driving `auto_google_sign_in()` / `auto_google_sign_in_async()`.

## Browser configuration

`browser_config_camoufox.py` holds the real, exported `BrowserConfig` (Camoufox/Firefox). `browser_config.py` is a stale DrissionPage/Chromium config that nothing imports — edit the `_camoufox` one.

`BrowserConfig` fields are read via `getattr(..., default)` in most call sites, so adding a field rarely breaks callers — but it must be threaded through both `TrendReq._init_camoufox` and `AsyncTrendReq._init_camoufox` to take effect.
