"""
Query setup shared by HTTP and browser mode
"""

import json
from itertools import product
from typing import List, Optional, Union

from pytrends_modern import exceptions
from pytrends_modern._widgets import WidgetClient
from pytrends_modern.config import VALID_GPROP


class PayloadMethods(WidgetClient):
    """Validates a query and prepares the client for the data methods"""

    browser_mode: bool
    _default_geo: Union[str, List[str]]
    _browser_timeframe: Optional[str]
    _browser_gprop: str
    _browser_category: int

    def build_payload(
        self,
        kw_list: List[str],
        cat: int = 0,
        timeframe: Optional[Union[str, List[str]]] = None,
        geo: Optional[Union[str, List[str]]] = None,
        gprop: str = "",
    ) -> None:
        """
        Build payload for Google Trends request

        Args:
            kw_list: List of keywords (max 5, browser mode supports 1)
            cat: Category ID (0 for all categories)
            timeframe: Time range (e.g., 'today 12-m', 'now 7-d'), or a list with
                one range per keyword-location pair. Defaults to 'today 5-y', in
                browser mode to BrowserConfig.timeframe.
            geo: Geographic location (e.g., 'US', 'GB', 'US-CA') or a list of them.
                Defaults to the geo passed to TrendReq(), '' means worldwide.
            gprop: Google property ('', 'images', 'news', 'youtube', 'froogle')

        Raises:
            ValueError: If parameters are invalid
            InvalidParameterError: If browser mode gets several ranges or locations

        Example:
            >>> pytrends.build_payload(['Python'], timeframe='today 12-m', geo='US')
        """
        if gprop not in VALID_GPROP:
            raise ValueError(f"gprop must be one of {VALID_GPROP}, got '{gprop}'")
        if len(kw_list) > 5:
            raise ValueError("Maximum 5 keywords allowed")
        if len(kw_list) == 0:
            raise ValueError("At least one keyword required")

        location = self._default_geo if geo is None else geo
        if self.browser_mode and (isinstance(timeframe, list) or isinstance(location, list)):
            raise exceptions.InvalidParameterError(
                "Browser mode supports 1 timeframe and 1 location per request"
            )

        pairs = list(product(kw_list, location if isinstance(location, list) else [location]))
        times = (
            timeframe if isinstance(timeframe, list) else [timeframe or "today 5-y"] * len(pairs)
        )
        if len(times) != len(pairs):
            raise ValueError(f"Expected {len(pairs)} timeframes, got {len(times)}")

        self._reset_widgets()
        self.kw_list = kw_list
        self.geo = location
        request = {
            "comparisonItem": [
                {"keyword": kw, "time": time, "geo": g} for (kw, g), time in zip(pairs, times)
            ],
            "category": cat,
            "property": gprop,
        }
        # Convert req to JSON string (required by Google's API)
        self.token_payload = {"hl": self.hl, "tz": self.tz, "req": json.dumps(request)}

        if not self.browser_mode:
            self._get_tokens()
        elif not isinstance(timeframe, list):
            self._browser_timeframe = timeframe
            self._browser_gprop = gprop
            self._browser_category = cat
