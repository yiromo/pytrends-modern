"""
Camoufox session shared by the sync and async clients
"""

import json
import os
import random
import time
from typing import Any, Dict, List, Optional, Tuple, Union
from urllib.parse import unquote

from pytrends_modern import exceptions
from pytrends_modern._flow import Flow
from pytrends_modern._profile import is_profile_configured
from pytrends_modern._signin import (
    find_sign_in_button,
    resolve_google_email,
    resolve_google_password,
    sign_in,
)
from pytrends_modern.browser_config_camoufox import BrowserConfig
from pytrends_modern.config import EXPLORE_URL
from pytrends_modern.utils import strip_jsonp_prefix

Signature = Tuple[Any, ...]


def _cache_key(url: str) -> Optional[str]:
    if "/trends/api/widgetdata/" not in url:
        return None
    if "/widgetdata/multiline" in url:
        return "interest_over_time"
    if "/widgetdata/comparedgeo" in url:
        return "interest_by_region"
    if "/widgetdata/relatedsearches" in url:
        # keywordType is URL-encoded inside the req parameter
        decoded_url = unquote(url)
        if 'keywordType":"ENTITY' in decoded_url:
            return "related_topics"
        if 'keywordType":"QUERY' in decoded_url:
            return "related_queries"
    return None


class BrowserSession:
    """
    Browser lifecycle, navigation and response capture

    Methods that touch Playwright are flows. TrendReq runs them with run_sync
    and AsyncTrendReq with run_async. The launch hooks below return whatever
    the matching Playwright API returns.
    """

    browser: Any = None

    def __init__(self, browser_config: Optional[BrowserConfig] = None) -> None:
        self.browser_config = browser_config
        self.browser = None
        self.browser_context: Any = None
        self.browser_page: Any = None
        self.browser_responses_cache: Dict[str, Any] = {}
        self._browser_cache_key: Optional[Signature] = None
        self._google_password: Optional[str] = None
        self.kw_list: List[str] = []
        self.geo: Union[str, List[str]] = ""

    def _browser_class(self) -> Any:
        raise NotImplementedError

    def _enter_browser(self) -> Any:
        raise NotImplementedError

    def _exit_browser(self) -> Any:
        raise NotImplementedError

    def _on_response(self, response: Any) -> Any:
        raise NotImplementedError

    @property
    def _config(self) -> BrowserConfig:
        if self.browser_config is None:
            raise exceptions.BrowserError("This method requires browser mode. Pass BrowserConfig.")
        return self.browser_config

    def _launch_options(self, profile_dir: str) -> Dict[str, Any]:
        config = self._config
        options: Dict[str, Any] = {
            "persistent_context": config.persistent_context,
            "headless": config.headless,
            "humanize": config.humanize,
            "os": config.os,
            "geoip": config.geoip,
            "proxy": None,
            "config": config.custom_config or None,
            "firefox_user_prefs": config.firefox_user_prefs or None,
        }
        if config.persistent_context:
            options["user_data_dir"] = profile_dir
        if config.proxy_server:
            proxy = {
                "server": config.proxy_server,
                "username": config.proxy_username,
                "password": config.proxy_password,
            }
            options["proxy"] = {name: value for name, value in proxy.items() if value}
        return options

    def _open_browser(self) -> Flow[None]:
        """Start a temporary or persistent Camoufox session."""
        config = self._config
        profile_dir = os.path.expanduser(config.user_data_dir)
        browser_class = self._browser_class()

        persistent = config.persistent_context
        profile_ready = persistent and is_profile_configured(profile_dir)
        if persistent and not profile_ready and not config.google_sign_in:
            raise exceptions.BrowserError(
                f"Camoufox profile not configured at: {profile_dir}\n"
                "You must set up your Google account login first:\n\n"
                "  from pytrends_modern.camoufox_setup import setup_profile\n"
                "  setup_profile()\n\n"
                "Or run from command line:\n"
                "  python -m pytrends_modern.camoufox_setup\n\n"
                "This will open a browser for you to log in to Google."
            )

        if config.google_sign_in:
            self._google_password = resolve_google_password(config.google_password)
            if not self._google_password:
                raise exceptions.ConfigurationError(
                    "google_sign_in=True but no password provided. "
                    "Set google_password in BrowserConfig or GOOGLE_ACC_PASSWORD env var."
                )

        try:
            self.browser = browser_class(**self._launch_options(profile_dir))
            session = yield self._enter_browser()
            self.browser_context = session if persistent else (yield session.new_context())
            pages = self.browser_context.pages
            self.browser_page = pages[0] if pages else (yield self.browser_context.new_page())
            self.browser_page.on("response", self._on_response)

            if config.google_sign_in and not profile_ready:
                yield from self._ensure_signed_in()
                self.browser_responses_cache.clear()
        except BaseException as e:
            yield from self._shutdown_browser()
            if not isinstance(e, Exception) or isinstance(e, exceptions.PyTrendsPlusError):
                raise
            raise exceptions.BrowserError(f"Failed to initialize Camoufox: {e}") from e

    def _shutdown_browser(self) -> Flow[None]:
        """Close browser if open"""
        if self.browser is None:
            return
        try:
            yield self._exit_browser()
        except Exception:
            pass
        self.browser = None
        self.browser_context = None
        self.browser_page = None

    def _sign_in(self) -> Flow[None]:
        email = resolve_google_email(self._config.google_email)
        yield from sign_in(self.browser_page, self._google_password or "", email=email)

    def _ensure_signed_in(self) -> Flow[None]:
        """Open Google Trends and sign in if the page shows a 'Sign in' link."""
        try:
            yield self.browser_page.goto(
                f"{EXPLORE_URL}?q=Python&legacy&hl=en-GB", wait_until="networkidle", timeout=60000
            )
            yield self.browser_page.wait_for_timeout(1000)
            yield from self._sign_in()
        except exceptions.BrowserError:
            raise
        except Exception as e:
            raise exceptions.BrowserError(f"Auto sign-in failed: {e}") from e

    def _store_response(self, response: Any) -> Flow[None]:
        """Cache the body of a Google Trends widget response."""
        key = _cache_key(response.url)
        if key is None:
            return
        try:
            body = yield response.body()
            self.browser_responses_cache[key] = json.loads(strip_jsonp_prefix(body))
        except Exception:
            pass

    def _browser_cache_valid(self, signature: Signature, key: str) -> bool:
        """
        Check whether the response cache holds ``key`` for the given navigation

        Args:
            signature: Identity of the navigation that must have filled the cache
            key: Cache key to look up

        Returns:
            True if the cache was populated by that navigation and has the key
        """
        return self._browser_cache_key == signature and bool(self.browser_responses_cache.get(key))

    def _wait_for_cached_keys(self, keys: Tuple[str, ...], timeout: float) -> Flow[bool]:
        """
        Pump Playwright events until every key is cached or the deadline passes

        Args:
            keys: Cache keys to wait for
            timeout: Maximum seconds to wait

        Returns:
            True if all keys arrived in time
        """
        deadline = time.monotonic() + timeout
        while not all(self.browser_responses_cache.get(k) for k in keys):
            if time.monotonic() >= deadline or self.browser_page is None:
                return False
            yield self.browser_page.wait_for_timeout(250)
        return True

    def _capture(
        self, url: str, signature: Signature, keys: Tuple[str, ...], timeout: float
    ) -> Flow[None]:
        """
        Open an Explore page and cache the widget responses it triggers

        Args:
            url: Explore page URL
            signature: Identity of this navigation
            keys: Cache keys the page is expected to fill
            timeout: Maximum seconds to wait for the keys

        Raises:
            BrowserError: If navigation or sign-in fails
        """
        page, config = self.browser_page, self._config
        if page is None:
            raise exceptions.BrowserError("Browser not initialized")

        yield page.wait_for_timeout(random.uniform(config.min_delay, config.max_delay) * 1000)
        self.browser_responses_cache.clear()
        self._browser_cache_key = signature

        try:
            yield page.goto(url, wait_until="networkidle", timeout=60000)
            yield from self._wait_for_cached_keys(keys, timeout)

            if self._google_password and (yield from find_sign_in_button(page)):
                yield from self._sign_in()
                yield page.wait_for_timeout(1000)
                self.browser_responses_cache.clear()
                yield page.goto(url, wait_until="networkidle", timeout=60000)
                yield from self._wait_for_cached_keys(keys, timeout)
        except exceptions.BrowserError:
            raise
        except Exception as e:
            raise exceptions.BrowserError(f"Failed to navigate to Google Trends: {e}") from e

    def _fetch_text(self, url: str) -> Flow[str]:
        """
        Download a URL with the cookies and proxy of the browser session

        Args:
            url: Target URL

        Returns:
            Response body

        Raises:
            BrowserError: If the browser is not running
            TooManyRequestsError: If rate limited (HTTP 429)
            ResponseError: For other HTTP errors
        """
        if self.browser_context is None:
            raise exceptions.BrowserError("Browser not initialized")
        response = yield self.browser_context.request.get(url)
        try:
            if response.status == 429:
                raise exceptions.TooManyRequestsError("Google Trends rate limit reached")
            if not response.ok:
                raise exceptions.ResponseError(f"Google Trends returned HTTP {response.status}")
            text: str = yield response.text()
            return text
        finally:
            yield response.dispose()
