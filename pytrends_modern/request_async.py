"""
Async Google Trends API request module with Camoufox support
"""

import json
from typing import Any, Dict, List
from urllib.parse import quote

import pandas as pd

from pytrends_modern import exceptions
from pytrends_modern._browser_data import BrowserData
from pytrends_modern._flow import run_async
from pytrends_modern._parsers import RelatedFrames
from pytrends_modern.browser_config_camoufox import BrowserConfig
from pytrends_modern.config import DEFAULT_HL, SUGGESTIONS_URL
from pytrends_modern.rss import TrendsRSS
from pytrends_modern.utils import strip_jsonp_prefix


class AsyncTrendReq(BrowserData):
    """
    Async Google Trends API with Camoufox browser mode support

    This class provides async methods for fetching Google Trends data
    using Camoufox's async API for better performance in async applications.

    Example:
        >>> import asyncio
        >>> from pytrends_modern import AsyncTrendReq, BrowserConfig
        >>> 
        >>> async def main():
        ...     config = BrowserConfig(headless=True, persistent_context=False)
        ...     async with AsyncTrendReq(browser_config=config) as pytrends:
        ...         pytrends.kw_list = ['Python']
        ...         df = await pytrends.interest_over_time()
        ...         print(df.head())
        >>> 
        >>> asyncio.run(main())
    """

    def __init__(self, browser_config: BrowserConfig):
        """
        Initialize async Google Trends request

        Args:
            browser_config: BrowserConfig instance for Camoufox
        """
        super().__init__(browser_config)

    async def __aenter__(self) -> "AsyncTrendReq":
        """Async context manager entry"""
        await run_async(self._open_browser())
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        """Async context manager exit"""
        await run_async(self._shutdown_browser())

    def _browser_class(self) -> Any:
        try:
            from camoufox.async_api import AsyncCamoufox
        except ImportError:
            raise ImportError(
                "Camoufox is required for async browser mode. "
                "Install with: pip install pytrends-modern[browser]"
            )
        return AsyncCamoufox

    def _enter_browser(self) -> Any:
        return self.browser.__aenter__()

    def _exit_browser(self) -> Any:
        return self.browser.__aexit__(None, None, None)

    async def _on_response(self, response: Any) -> None:
        await run_async(self._store_response(response))

    async def suggestions(self, keyword: str, hl: str = DEFAULT_HL) -> List[Dict[str, Any]]:
        """Get autocomplete suggestions using the active browser session."""
        url = f"{SUGGESTIONS_URL}{quote(keyword, safe='')}?hl={quote(hl, safe='')}"
        text = await run_async(self._fetch_text(url))
        try:
            data = json.loads(strip_jsonp_prefix(text))
        except json.JSONDecodeError as e:
            raise exceptions.ResponseError("Invalid autocomplete response") from e
        topics: List[Dict[str, Any]] = data.get("default", {}).get("topics", [])
        return topics

    async def realtime_trending_searches(
        self, pn: str = "US", cat: str = "all", count: int = 300
    ) -> pd.DataFrame:
        """Return up to count RSS titles using the active browser session."""
        if cat != "all":
            raise exceptions.InvalidParameterError("RSS only supports cat='all'")
        rss = TrendsRSS()
        text = await run_async(self._fetch_text(rss._feed_url(pn)))
        return rss._realtime_frame(rss._titles(text), count)

    async def interest_over_time(self) -> pd.DataFrame:
        """
        Get interest over time data (async)

        Returns:
            DataFrame with date index and columns for each keyword
        """
        return await run_async(self._browser_timeline())

    async def interest_by_region(self, inc_geo_code: bool = False) -> pd.DataFrame:
        """
        Get interest by region data (async)

        Args:
            inc_geo_code: Include geographic codes in results

        Returns:
            DataFrame with region index
        """
        return await run_async(self._browser_regions(inc_geo_code))

    async def related_topics(self) -> Dict[str, RelatedFrames]:
        """
        Get related topics (async)

        Returns:
            Dict with keyword as key and dict of 'top'/'rising' DataFrames as value
        """
        return await run_async(self._browser_related("related_topics"))

    async def related_queries(self) -> Dict[str, RelatedFrames]:
        """
        Get related queries (async)

        Returns:
            Dict with keyword as key and dict of 'top'/'rising' DataFrames as value
        """
        return await run_async(self._browser_related("related_queries"))

    async def trending_analysis_topics(
        self,
        timeframe: str = "today 1-m",
        geo: str = "",
        hl: str = "en",
        gprop: str = "",
    ) -> RelatedFrames:
        """
        Get trending analysis topics (async) — Explore page without query keyword.

        Args:
            timeframe: Time range (e.g. 'now 7-d', 'today 1-m')
            geo: Country code (e.g. 'RU', 'KZ', 'US'). Empty = worldwide.
            hl: Language code (e.g. 'en', 'ru')
            gprop: Google property ('' for web, 'youtube', 'news', etc.)

        Returns:
            Dictionary with 'top' and 'rising' DataFrames of trending topics.
        """
        return await run_async(self._browser_analysis("topics", timeframe, geo, hl, gprop))

    async def trending_analysis_queries(
        self,
        timeframe: str = "today 1-m",
        geo: str = "",
        hl: str = "en",
        gprop: str = "",
    ) -> RelatedFrames:
        """
        Get trending analysis queries (async) — Explore page without query keyword.

        Args:
            timeframe: Time range (e.g. 'now 7-d', 'today 1-m')
            geo: Country code (e.g. 'RU', 'KZ', 'US'). Empty = worldwide.
            hl: Language code (e.g. 'en', 'ru')
            gprop: Google property ('' for web, 'youtube', 'news', etc.)

        Returns:
            Dictionary with 'top' and 'rising' DataFrames of trending queries.
        """
        return await run_async(self._browser_analysis("queries", timeframe, geo, hl, gprop))

    async def trending_analysis_merged(
        self,
        timeframe: str = "today 1-m",
        geo: str = "",
        hl: str = "en",
        gprop: str = "",
    ) -> Dict[str, RelatedFrames]:
        """
        Get both trending topics and queries in a single browser navigation (async).

        Args:
            timeframe: Time range (e.g. 'now 7-d', 'today 1-m')
            geo: Country code (e.g. 'RU', 'KZ', 'US'). Empty = worldwide.
            hl: Language code (e.g. 'en', 'ru')
            gprop: Google property ('' for web, 'youtube', 'news', etc.)

        Returns:
            Dictionary with 'topics' and 'queries' keys, each containing
            {'top': DataFrame, 'rising': DataFrame}.
        """
        return await run_async(self._browser_analysis_merged(timeframe, geo, hl, gprop))
