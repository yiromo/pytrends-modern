"""
Main Google Trends API request module
"""

import json
import warnings
from typing import Any, Dict, List, Literal, Optional, Tuple, Union
from urllib.parse import urlencode

import pandas as pd

from pytrends_modern import exceptions
from pytrends_modern._analysis import AnalysisMethods
from pytrends_modern._discovery import DiscoveryMethods
from pytrends_modern._flow import run_sync
from pytrends_modern._parsers import RelatedFrames
from pytrends_modern._payload import PayloadMethods
from pytrends_modern.browser_config_camoufox import BrowserConfig
from pytrends_modern.config import (
    DEFAULT_BACKOFF_FACTOR,
    DEFAULT_GEO,
    DEFAULT_HL,
    DEFAULT_RETRIES,
    DEFAULT_TIMEOUT,
    DEFAULT_TZ,
)
from pytrends_modern.utils import strip_jsonp_prefix

_JSON_TYPES = ("application/json", "application/javascript", "text/javascript")


class TrendReq(DiscoveryMethods, PayloadMethods, AnalysisMethods):
    """
    Google Trends API - Enhanced version

    Features:
    - Full pytrends compatibility
    - Enhanced error handling with automatic retries
    - Proxy rotation support
    - User agent rotation
    - Better rate limit handling
    - Type hints throughout

    Example:
        >>> pytrends = TrendReq(hl='en-US', tz=360)
        >>> pytrends.build_payload(['Python', 'JavaScript'], timeframe='today 12-m')
        >>> df = pytrends.interest_over_time()
    """

    def __init__(
        self,
        hl: str = DEFAULT_HL,
        tz: int = DEFAULT_TZ,
        geo: str = DEFAULT_GEO,
        timeout: Tuple[int, int] = DEFAULT_TIMEOUT,
        proxies: Optional[Union[List[str], Dict[str, str]]] = None,
        retries: int = DEFAULT_RETRIES,
        backoff_factor: float = DEFAULT_BACKOFF_FACTOR,
        requests_args: Optional[Dict[str, Any]] = None,
        rotate_user_agent: bool = True,
        browser_config: Optional[BrowserConfig] = None,
    ):
        """
        Initialize Google Trends API client

        Args:
            hl: Language code (e.g., 'en-US', 'es-ES')
            tz: Timezone offset in minutes (e.g., 360 for US CST)
            geo: Default location for build_payload() (e.g., 'US', 'GB', 'US-CA')
            timeout: (connect_timeout, read_timeout) in seconds
            proxies: List of proxy URLs or dict of proxies {'http': '...', 'https': '...'}
            retries: Number of retry attempts
            backoff_factor: Backoff factor for exponential backoff
            requests_args: Additional arguments to pass to requests
            rotate_user_agent: Whether to pick a random user agent for this client
            browser_config: Camoufox browser configuration (experimental).
                Browser mode supports 1 keyword and 1 location per request.
                Close the client with close() or a with block.
        """
        super().__init__(browser_config)
        self.browser_mode = browser_config is not None
        self.tz = tz
        self.geo = geo
        self._default_geo = geo
        self.token_payload = {}
        self._reset_widgets()
        self._configure_http(
            hl, timeout, proxies, retries, backoff_factor, requests_args, rotate_user_agent
        )

        if self.browser_mode:
            warnings.warn(
                "Camoufox browser mode is EXPERIMENTAL and has limitations:\n"
                "   - Only 1 keyword supported (no keyword comparison)\n"
                "   - Only persistent profiles retain login sessions",
                UserWarning,
                stacklevel=2,
            )
            run_sync(self._open_browser())
        else:
            self.cookies = self._get_google_cookie()

    def _browser_class(self) -> Any:
        try:
            from camoufox.sync_api import Camoufox
        except ImportError:
            raise ImportError(
                "Camoufox is required for browser mode. "
                "Install with: pip install pytrends-modern[browser]"
            )
        return Camoufox

    def _enter_browser(self) -> Any:
        return self.browser.__enter__()

    def _exit_browser(self) -> Any:
        return self.browser.__exit__(None, None, None)

    def _on_response(self, response: Any) -> None:
        run_sync(self._store_response(response))

    def _close_browser(self) -> None:
        run_sync(self._shutdown_browser())

    def close(self) -> None:
        """
        Close the browser if this client started one

        Example:
            >>> pytrends = TrendReq(browser_config=BrowserConfig(persistent_context=False))
            >>> pytrends.close()
        """
        self._close_browser()

    def __enter__(self) -> "TrendReq":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def __del__(self) -> None:
        """Cleanup browser on object deletion"""
        self._close_browser()

    def _get_text(self, url: str) -> str:
        if self.browser_mode:
            return run_sync(self._fetch_text(url))
        return self._request(url).text

    def _get_data(
        self, url: str, method: str = PayloadMethods.GET_METHOD, **kwargs: Any
    ) -> Dict[str, Any]:
        """
        Send request to Google Trends and return JSON response

        Browser mode sends the request through the browser session, so it uses
        the proxy and cookies of the browser.

        Args:
            url: Target URL
            method: HTTP method ('get' or 'post')
            **kwargs: Additional arguments for request

        Returns:
            Parsed JSON response as dictionary

        Raises:
            exceptions.TooManyRequestsError: If rate limited (HTTP 429)
            exceptions.ResponseError: For other HTTP errors
        """
        if self.browser_mode:
            text = run_sync(self._fetch_text(f"{url}?{urlencode(kwargs.get('params', {}))}"))
        else:
            response = self._request(url, method, **kwargs)
            content_type = response.headers.get("Content-Type", "")
            if not any(t in content_type for t in _JSON_TYPES):
                raise exceptions.ResponseError.from_response(response)
            text = response.text
        try:
            data: Dict[str, Any] = json.loads(strip_jsonp_prefix(text))
        except json.JSONDecodeError as e:
            raise exceptions.ResponseError(f"Invalid JSON response: {str(e)}") from e
        return data

    def interest_over_time(self) -> pd.DataFrame:
        """
        Get interest over time data

        Returns:
            DataFrame with date index and columns for each keyword.
            Includes 'isPartial' column indicating if latest data is partial.

        Example:
            >>> pytrends.build_payload(['Python'], timeframe='today 12-m')
            >>> df = pytrends.interest_over_time()
            >>> print(df.head())
        """
        if self.browser_mode:
            return run_sync(self._browser_timeline())
        return self._http_timeline()

    def interest_by_region(
        self,
        resolution: Literal["COUNTRY", "REGION", "CITY", "DMA"] = "COUNTRY",
        inc_low_vol: bool = False,
        inc_geo_code: bool = False,
    ) -> pd.DataFrame:
        """
        Get interest by geographic region

        Args:
            resolution: Geographic resolution level
            inc_low_vol: Include regions with low search volume
            inc_geo_code: Include geographic codes in output

        Returns:
            DataFrame with geographic distribution of search interest

        Example:
            >>> pytrends.build_payload(['Python'], geo='US')
            >>> df = pytrends.interest_by_region(resolution='REGION')
            >>> print(df.head())
        """
        if self.browser_mode:
            return run_sync(self._browser_regions(inc_geo_code))
        return self._http_regions(resolution, inc_low_vol, inc_geo_code)

    def related_topics(self) -> Dict[str, RelatedFrames]:
        """
        Get related topics for each keyword

        Returns:
            Dictionary with keywords as keys, each containing:
                - 'top': DataFrame of top related topics
                - 'rising': DataFrame of rising related topics

        Example:
            >>> pytrends.build_payload(['Python'])
            >>> topics = pytrends.related_topics()
            >>> print(topics['Python']['top'].head())
        """
        if self.browser_mode:
            return run_sync(self._browser_related("related_topics"))
        return self._http_related_topics()

    def related_queries(self) -> Dict[str, RelatedFrames]:
        """
        Get related search queries for each keyword

        Returns:
            Dictionary with keywords as keys, each containing:
                - 'top': DataFrame of top related queries
                - 'rising': DataFrame of rising related queries

        Example:
            >>> pytrends.build_payload(['Python'])
            >>> queries = pytrends.related_queries()
            >>> print(queries['Python']['top'].head())
        """
        if self.browser_mode:
            return run_sync(self._browser_related("related_queries"))
        return self._http_related_queries()
