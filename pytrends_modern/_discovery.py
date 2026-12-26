"""
Keyword-independent Google Trends methods: trending, suggestions, categories
"""

from typing import Any, Dict, List, Optional
from urllib.parse import quote

import pandas as pd

from pytrends_modern import exceptions
from pytrends_modern.config import CATEGORIES_URL, SUGGESTIONS_URL, TOP_CHARTS_URL
from pytrends_modern.rss import TrendsRSS


class DiscoveryMethods:
    """Methods of TrendReq that need no build_payload() call"""

    hl: str

    def _get_text(self, url: str) -> str:
        raise NotImplementedError

    def _get_data(self, url: str, method: str = "get", **kwargs: Any) -> Dict[str, Any]:
        raise NotImplementedError

    def trending_searches(self, pn: str = "united_states") -> pd.DataFrame:
        """
        Get trending searches for a country

        Args:
            pn: Country name (e.g., 'united_states', 'united_kingdom')

        Returns:
            DataFrame of trending searches

        Example:
            >>> pytrends = TrendReq()
            >>> df = pytrends.trending_searches(pn='united_states')
            >>> print(df.head())
        """
        return self.today_searches(pn).to_frame()

    def today_searches(self, pn: str = "US") -> pd.Series:
        """
        Return titles from the current Google Trends RSS feed for a country.

        Args:
            pn: Country code or name

        Returns:
            Series of trend titles

        Example:
            >>> TrendReq().today_searches('KZ').head()
        """
        return pd.Series(self._rss_titles(pn), dtype=object)

    def _rss_titles(self, pn: str) -> List[str]:
        rss = TrendsRSS()
        return rss._titles(self._get_text(rss._feed_url(pn)))

    def realtime_trending_searches(
        self, pn: str = "US", cat: str = "all", count: int = 300
    ) -> pd.DataFrame:
        """
        Return up to count RSS titles. The feed supplies no entity names or categories.

        Args:
            pn: Country code or name
            cat: Only 'all' is supported
            count: Maximum number of titles

        Returns:
            DataFrame with a title column

        Raises:
            InvalidParameterError: If cat is not 'all'

        Example:
            >>> TrendReq().realtime_trending_searches('GB', count=5)
        """
        if cat != "all":
            raise exceptions.InvalidParameterError("RSS only supports cat='all'")
        return TrendsRSS._realtime_frame(self._rss_titles(pn), count)

    def top_charts(
        self, date: int, hl: str = "en-US", tz: int = 300, geo: str = "GLOBAL"
    ) -> Optional[pd.DataFrame]:
        """
        Get top charts for a specific year

        Google has removed this endpoint and answers HTTP 404 for every year, so
        the method raises ResponseError until the endpoint returns.

        Args:
            date: Year (e.g., 2023, 2024)
            hl: Language
            tz: Timezone offset
            geo: Geographic location

        Returns:
            DataFrame of top charts, or None if not available

        Raises:
            ResponseError: If Google rejects the request

        Example:
            >>> pytrends = TrendReq()
            >>> df = pytrends.top_charts(date=2024, geo='US')
            >>> print(df.head())
        """
        # Validate date
        try:
            date = int(date)
        except (ValueError, TypeError):
            raise ValueError("date must be a year in format YYYY")

        params = {"hl": hl, "tz": tz, "date": date, "geo": geo, "isMobile": False}
        data = self._get_data(url=TOP_CHARTS_URL, params=params)

        try:
            return pd.DataFrame(data["topCharts"][0]["listItems"])
        except (KeyError, IndexError):
            return None

    def suggestions(self, keyword: str) -> List[Dict[str, Any]]:
        """
        Get keyword suggestions from Google Trends autocomplete

        Args:
            keyword: Search keyword

        Returns:
            List of suggestion dictionaries

        Example:
            >>> pytrends = TrendReq()
            >>> suggestions = pytrends.suggestions('python')
            >>> for s in suggestions:
            ...     print(s['title'])
        """
        data = self._get_data(url=SUGGESTIONS_URL + quote(keyword, safe=""), params={"hl": self.hl})
        topics: List[Dict[str, Any]] = data.get("default", {}).get("topics", [])
        return topics

    def categories(self) -> Dict[str, Any]:
        """
        Get available category data from Google Trends

        Returns:
            Dictionary of available categories

        Example:
            >>> pytrends = TrendReq()
            >>> cats = pytrends.categories()
            >>> print(cats)
        """
        return self._get_data(url=CATEGORIES_URL, params={"hl": self.hl})
