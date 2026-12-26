"""
Google Trends data flows on top of the browser session
"""

import logging
from datetime import datetime
from typing import Any, Dict, Optional, Tuple
from urllib.parse import quote

import pandas as pd

from pytrends_modern import exceptions
from pytrends_modern._browser import BrowserSession, Signature
from pytrends_modern._flow import Flow
from pytrends_modern._parsers import (
    RelatedFrames,
    parse_regions,
    parse_related,
    parse_timeline,
)
from pytrends_modern._svg import chart_to_frame, read_chart
from pytrends_modern.config import EXPLORE_URL

logger = logging.getLogger(__name__)


class BrowserData(BrowserSession):
    """Turns captured Explore responses into DataFrames"""

    _EXPLORE_CACHE_KEYS = (
        "interest_over_time",
        "interest_by_region",
        "related_topics",
        "related_queries",
    )
    _ANALYSIS_CACHE_KEYS = ("related_topics", "related_queries")
    _EXPLORE_WAIT_SECONDS = 5.0
    _ANALYSIS_WAIT_SECONDS = 8.0

    _browser_timeframe: Optional[str] = None
    _browser_gprop = ""
    _browser_category = 0

    def _keyword(self) -> str:
        if len(self.kw_list) != 1:
            raise exceptions.InvalidParameterError(
                f"Browser mode only supports 1 keyword. You provided: {len(self.kw_list)}"
            )
        return self.kw_list[0]

    def _timeframe(self) -> str:
        return self._browser_timeframe or self._config.timeframe

    def _explore_target(self) -> Tuple[str, Signature]:
        """
        Build the Explore URL for the current keyword and query settings

        Returns:
            URL and the signature that identifies its responses in the cache

        Raises:
            InvalidParameterError: If the query needs a comparison
        """
        keyword, timeframe = self._keyword(), self._timeframe()
        if not isinstance(self.geo, str):
            raise exceptions.InvalidParameterError("Browser mode only supports 1 location")
        gprop = self._browser_gprop or ("youtube" if self._config.youtube else "")

        url = f"{EXPLORE_URL}?"
        # Past 12 months - no date parameter needed
        if timeframe != "today 12-m":
            url += f"date={quote(timeframe)}&"
        if self.geo:
            url += f"geo={quote(self.geo)}&"
        if self._browser_category:
            url += f"cat={self._browser_category}&"
        url += f"q={quote(keyword)}"
        if gprop:
            url += f"&gprop={gprop}"
        signature = ("explore", keyword, timeframe, self.geo, gprop, self._browser_category)
        return f"{url}&legacy&hl=en-GB", signature

    def _explore_response(self, key: str, attempts: int = 1) -> Flow[Any]:
        """
        Return a captured response, opening the Explore page when it is not cached

        Args:
            key: Cache key of the widget
            attempts: Maximum number of page loads

        Returns:
            Parsed response, or None if Google sent none
        """
        url, signature = self._explore_target()
        for _ in range(attempts):
            if self._browser_cache_valid(signature, key):
                break
            yield from self._capture(
                url, signature, self._EXPLORE_CACHE_KEYS, self._EXPLORE_WAIT_SECONDS
            )
        return self.browser_responses_cache.get(key)

    def _browser_timeline(self) -> Flow[pd.DataFrame]:
        data = yield from self._explore_response("interest_over_time", attempts=2)
        if data:
            return parse_timeline(data, self.kw_list)
        try:
            chart = yield from read_chart(self.browser_page)
            df = chart_to_frame(chart, self._keyword(), self._timeframe(), datetime.now())
        except exceptions.ResponseError:
            raise
        except Exception as e:
            raise exceptions.ResponseError(f"Failed to scrape SVG chart: {e}") from e
        logger.warning("Google sent no timeline data, values were read from the chart")
        return df

    def _browser_regions(self, inc_geo_code: bool) -> Flow[pd.DataFrame]:
        data = yield from self._explore_response("interest_by_region")
        if not data:
            raise exceptions.ResponseError("Failed to capture interest_by_region API response")
        return parse_regions(data, self.kw_list, inc_geo_code)

    def _browser_related(self, key: str) -> Flow[Dict[str, RelatedFrames]]:
        data = yield from self._explore_response(key)
        if not data:
            raise exceptions.ResponseError(f"Failed to capture {key} API response")
        return {self._keyword(): parse_related(data)}

    def _analysis_responses(
        self, keys: Tuple[str, ...], timeframe: str, geo: str, hl: str, gprop: str
    ) -> Flow[Dict[str, Any]]:
        """
        Open the Explore page without a query and capture trending
        analysis responses (related topics + queries) via network interception.

        Args:
            keys: Cache keys the caller needs
            timeframe: Time range (e.g. 'now 7-d', 'today 1-m')
            geo: Country code (e.g. 'RU', 'KZ') or empty for worldwide
            hl: Language code (e.g. 'en', 'ru')
            gprop: Google property ('', 'youtube', 'news', etc.)

        Returns:
            Responses by cache key, None where Google sent none
        """
        signature = ("analysis", timeframe, geo, hl, gprop)
        url = f"{EXPLORE_URL}?date={quote(timeframe)}"
        if geo:
            url += f"&geo={geo}"
        if gprop:
            url += f"&gprop={gprop}"
        url += f"&hl={hl}"

        for _ in range(2):
            if all(self._browser_cache_valid(signature, key) for key in keys):
                break
            yield from self._capture(
                url, signature, self._ANALYSIS_CACHE_KEYS, self._ANALYSIS_WAIT_SECONDS
            )
        return {key: self.browser_responses_cache.get(key) for key in keys}

    def _browser_analysis(
        self, kind: str, timeframe: str, geo: str, hl: str, gprop: str
    ) -> Flow[RelatedFrames]:
        key = f"related_{kind}"
        data = yield from self._analysis_responses((key,), timeframe, geo, hl, gprop)
        if not data[key]:
            raise exceptions.ResponseError(f"Failed to capture trending analysis {kind} response")
        return parse_related(data[key])

    def _browser_analysis_merged(
        self, timeframe: str, geo: str, hl: str, gprop: str
    ) -> Flow[Dict[str, RelatedFrames]]:
        data = yield from self._analysis_responses(
            self._ANALYSIS_CACHE_KEYS, timeframe, geo, hl, gprop
        )
        return {
            kind: parse_related(data[f"related_{kind}"] or {}) for kind in ("topics", "queries")
        }
