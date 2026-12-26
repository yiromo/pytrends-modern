"""
RSS Feed module for fast real-time Google Trends data
"""

import logging
from typing import Any, Dict, List, Optional

import pandas as pd
import requests

from pytrends_modern._rss_feed import OutputFormat, Trends, format_trends, parse_feed
from pytrends_modern.config import COUNTRIES, US_STATES
from pytrends_modern.exceptions import DownloadError, InvalidParameterError

logger = logging.getLogger(__name__)


class TrendsRSS:
    """
    Google Trends RSS Feed API

    Fast access to real-time trending searches with rich media.

    Features:
    - 0.2 second response time
    - News articles and headlines
    - Images for each trend
    - Traffic volume data
    - Multiple output formats

    Example:
        >>> rss = TrendsRSS()
        >>> trends = rss.get_trends(geo='US')
        >>> for trend in trends:
        ...     print(f"{trend['title']}: {trend['traffic']}")
    """

    RSS_URL_TEMPLATE = "https://trends.google.com/trending/rss?geo={geo}"

    def __init__(self, timeout: int = 10):
        """
        Initialize TrendsRSS client

        Args:
            timeout: Request timeout in seconds
        """
        self.timeout = timeout

    def _validate_geo(self, geo: str) -> str:
        """
        Validate geographic parameter

        Google serves feeds for more countries than COUNTRIES lists, so any
        two-letter code passes and Google rejects the unknown ones.

        Args:
            geo: Country or US state code

        Returns:
            Validated geo code (uppercase)

        Raises:
            InvalidParameterError: If geo is invalid
        """
        geo = geo.upper()

        is_country_code = len(geo) == 2 and geo.isascii() and geo.isalpha()
        if is_country_code or geo in US_STATES:
            return geo

        # Suggest similar matches
        all_geos = list(COUNTRIES.keys()) + list(US_STATES.keys())
        similar = [code for code in all_geos if code.startswith(geo[0])][:5] if geo else []

        error_msg = f"Invalid geo code '{geo}'."
        if similar:
            error_msg += f" Did you mean: {', '.join(similar)}?"
        error_msg += f"\n\nAvailable: {len(COUNTRIES)} countries, {len(US_STATES)} US states"
        error_msg += "\nExamples: 'US', 'GB', 'CA', 'US-CA', 'US-NY'"

        raise InvalidParameterError(error_msg)

    def _feed_url(self, country: str) -> str:
        name = country.replace("_", " ").casefold()
        geo = next((code for code, label in COUNTRIES.items() if label.casefold() == name), country)
        return self.RSS_URL_TEMPLATE.format(geo=self._validate_geo(geo))

    def _titles(self, xml: str) -> List[str]:
        trends = parse_feed(xml, include_images=False, include_articles=False)
        return [trend["title"] for trend in trends if trend["title"]]

    @staticmethod
    def _realtime_frame(titles: List[str], count: int) -> pd.DataFrame:
        return pd.DataFrame({"title": titles[: max(0, count)]})

    def get_trends(
        self,
        geo: str = "US",
        output_format: OutputFormat = "dict",
        include_images: bool = True,
        include_articles: bool = True,
        max_articles_per_trend: int = 5,
    ) -> Trends:
        """
        Get trending searches from RSS feed

        Args:
            geo: Country or US state code (e.g., 'US', 'GB', 'US-CA')
            output_format: Output format ('dict', 'json', 'csv', 'dataframe')
            include_images: Include trend images
            include_articles: Include news articles
            max_articles_per_trend: Maximum articles per trend

        Returns:
            Trends data in specified format

        Raises:
            InvalidParameterError: If parameters are invalid
            DownloadError: If download fails

        Example:
            >>> rss = TrendsRSS()
            >>> trends = rss.get_trends(geo='US', output_format='dataframe')
            >>> print(trends.head())
        """
        # Validate geo
        geo = self._validate_geo(geo)

        # Build URL
        url = self.RSS_URL_TEMPLATE.format(geo=geo)

        # Fetch RSS feed
        try:
            response = requests.get(url, timeout=self.timeout)
            response.raise_for_status()
        except requests.RequestException as e:
            raise DownloadError(f"Failed to download RSS feed: {str(e)}")

        # Parse feed
        trends = parse_feed(
            response.text,
            include_images=include_images,
            include_articles=include_articles,
            max_articles_per_trend=max_articles_per_trend,
        )

        # Format output
        return format_trends(trends, output_format)

    def get_available_geos(self) -> Dict[str, str]:
        """
        Get dictionary of available geographic locations

        Returns:
            Dictionary mapping geo codes to location names

        Example:
            >>> rss = TrendsRSS()
            >>> geos = rss.get_available_geos()
            >>> print(f"Available countries: {len([g for g in geos if '-' not in g])}")
        """
        return {**COUNTRIES, **US_STATES}

    def get_trends_for_multiple_geos(
        self, geos: List[str], output_format: OutputFormat = "dict", **kwargs: Any
    ) -> Dict[str, Optional[Trends]]:
        """
        Get trends for multiple geographic locations

        Args:
            geos: List of geo codes
            output_format: Output format for each geo
            **kwargs: Additional arguments passed to get_trends()

        Returns:
            Dictionary mapping geo codes to their trends

        Example:
            >>> rss = TrendsRSS()
            >>> trends = rss.get_trends_for_multiple_geos(
            ...     geos=['US', 'GB', 'CA'],
            ...     output_format='dataframe'
            ... )
            >>> for geo, df in trends.items():
            ...     print(f"{geo}: {len(df)} trends")
        """
        results: Dict[str, Optional[Trends]] = {}

        for geo in geos:
            try:
                results[geo] = self.get_trends(geo=geo, output_format=output_format, **kwargs)
            except Exception as e:
                logger.warning("Failed to get trends for %s: %s", geo, e)
                results[geo] = [] if output_format == "dict" else None

        return results
