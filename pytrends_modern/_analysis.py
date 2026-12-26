"""
Trending analysis methods of the sync client
"""

from typing import Dict

from pytrends_modern._browser_data import BrowserData
from pytrends_modern._flow import run_sync
from pytrends_modern._parsers import RelatedFrames


class AnalysisMethods(BrowserData):
    """Explore page analysis without a keyword, browser mode only"""

    def trending_analysis_topics(
        self,
        timeframe: str = "today 1-m",
        geo: str = "",
        hl: str = "en",
        gprop: str = "",
    ) -> RelatedFrames:
        """
        Get trending analysis topics from the Google Trends Explore page
        without a specific query keyword. Returns top and rising topics.

        Browser mode only — navigates to the Explore page and captures the
        relatedsearches (ENTITY) API response via network interception.

        Args:
            timeframe: Time range (e.g. 'now 7-d', 'today 1-m', 'today 12-m')
            geo: Country code (e.g. 'RU', 'KZ', 'US'). Empty = worldwide.
            hl: Language code (e.g. 'en', 'ru')
            gprop: Google property ('' for web, 'youtube', 'news', etc.)

        Returns:
            Dictionary with 'top' and 'rising' DataFrames of trending topics.
            Each topic has: topic_mid, topic_title, topic_type, value, link.

        Example:
            >>> config = BrowserConfig(headless=False)
            >>> pytrends = TrendReq(browser_config=config)
            >>> result = pytrends.trending_analysis_topics(
            ...     timeframe='now 7-d', geo='RU', hl='ru', gprop='youtube'
            ... )
            >>> print(result['top'].head())
        """
        return run_sync(self._browser_analysis("topics", timeframe, geo, hl, gprop))

    def trending_analysis_queries(
        self,
        timeframe: str = "today 1-m",
        geo: str = "",
        hl: str = "en",
        gprop: str = "",
    ) -> RelatedFrames:
        """
        Get trending analysis queries from the Google Trends Explore page
        without a specific query keyword. Returns top and rising queries.

        Browser mode only — navigates to the Explore page and captures the
        relatedsearches (QUERY) API response via network interception.

        Args:
            timeframe: Time range (e.g. 'now 7-d', 'today 1-m', 'today 12-m')
            geo: Country code (e.g. 'RU', 'KZ', 'US'). Empty = worldwide.
            hl: Language code (e.g. 'en', 'ru')
            gprop: Google property ('' for web, 'youtube', 'news', etc.)

        Returns:
            Dictionary with 'top' and 'rising' DataFrames of trending queries.
            Each query has: query, value, link.

        Example:
            >>> config = BrowserConfig(headless=False)
            >>> pytrends = TrendReq(browser_config=config)
            >>> result = pytrends.trending_analysis_queries(
            ...     timeframe='now 7-d', geo='RU', hl='ru', gprop='youtube'
            ... )
            >>> print(result['top'].head())
        """
        return run_sync(self._browser_analysis("queries", timeframe, geo, hl, gprop))

    def trending_analysis_merged(
        self,
        timeframe: str = "today 1-m",
        geo: str = "",
        hl: str = "en",
        gprop: str = "",
    ) -> Dict[str, RelatedFrames]:
        """
        Get both trending topics and trending queries in a single browser navigation.

        Makes one navigation to the Explore page (no query keyword) and returns
        both relatedsearches ENTITY (topics) and QUERY (queries) responses together.

        Args:
            timeframe: Time range (e.g. 'now 7-d', 'today 1-m', 'today 12-m')
            geo: Country code (e.g. 'RU', 'KZ', 'US'). Empty = worldwide.
            hl: Language code (e.g. 'en', 'ru')
            gprop: Google property ('' for web, 'youtube', 'news', etc.)

        Returns:
            Dictionary with 'topics' and 'queries' keys, each containing
            {'top': DataFrame, 'rising': DataFrame}.

        Example:
            >>> config = BrowserConfig(headless=False)
            >>> pytrends = TrendReq(browser_config=config)
            >>> result = pytrends.trending_analysis_merged(
            ...     timeframe='now 7-d', geo='RU', hl='ru', gprop='youtube'
            ... )
            >>> print(result['topics']['top'].head())
            >>> print(result['queries']['top'].head())
        """
        return run_sync(self._browser_analysis_merged(timeframe, geo, hl, gprop))
