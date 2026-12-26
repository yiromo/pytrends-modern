"""
Widget tokens and widget data requests of the Google Trends HTTP API
"""

import json
from typing import Any, Dict, List, Union

import pandas as pd

from pytrends_modern import exceptions
from pytrends_modern._http import HttpClient
from pytrends_modern._parsers import RelatedFrames, parse_regions, parse_related, parse_timeline
from pytrends_modern.config import (
    GENERAL_URL,
    INTEREST_BY_REGION_URL,
    INTEREST_OVER_TIME_URL,
    RELATED_QUERIES_URL,
)


def _widget_keyword(widget: Dict[str, Any]) -> str:
    try:
        restriction = widget["request"]["restriction"]["complexKeywordsRestriction"]
        return str(restriction["keyword"][0]["value"])
    except (KeyError, IndexError):
        return ""


class WidgetClient(HttpClient):
    """Fetches explore tokens and the data behind each widget"""

    kw_list: List[str]
    geo: Union[str, List[str]]
    tz: int
    token_payload: Dict[str, Any]

    def _reset_widgets(self) -> None:
        self.interest_over_time_widget: Dict[str, Any] = {}
        self.interest_by_region_widget: Dict[str, Any] = {}
        self.related_topics_widget_list: List[Dict[str, Any]] = []
        self.related_queries_widget_list: List[Dict[str, Any]] = []

    def _get_data(self, url: str, method: str = "get", **kwargs: Any) -> Dict[str, Any]:
        raise NotImplementedError

    def _get_tokens(self) -> None:
        """
        Get API tokens from Google Trends for different widget types

        This method must be called after build_payload() to retrieve
        the necessary tokens for subsequent API calls.
        """
        widgets = self._get_data(
            url=GENERAL_URL, method=self.POST_METHOD, params=self.token_payload
        )["widgets"]

        for widget in widgets:
            widget_id = widget.get("id", "")
            if widget_id == "TIMESERIES":
                self.interest_over_time_widget = widget
            elif widget_id == "GEO_MAP" and not self.interest_by_region_widget:
                self.interest_by_region_widget = widget
            elif "RELATED_TOPICS" in widget_id:
                self.related_topics_widget_list.append(widget)
            elif "RELATED_QUERIES" in widget_id:
                self.related_queries_widget_list.append(widget)

    def _widget_data(self, url: str, widget: Dict[str, Any]) -> Dict[str, Any]:
        params = {
            "req": json.dumps(widget["request"]),
            "token": widget["token"],
            "tz": self.tz,
        }
        return self._get_data(url=url, method=self.GET_METHOD, params=params)

    def _http_timeline(self) -> pd.DataFrame:
        if not self.interest_over_time_widget:
            raise exceptions.ResponseError(
                "No interest over time widget available. Call build_payload() first."
            )
        data = self._widget_data(INTEREST_OVER_TIME_URL, self.interest_over_time_widget)
        geos = self.geo if isinstance(self.geo, list) else [self.geo]
        return parse_timeline(data, self.kw_list, geos)

    def _http_regions(self, resolution: str, inc_low_vol: bool, inc_geo_code: bool) -> pd.DataFrame:
        if not self.interest_by_region_widget:
            raise exceptions.ResponseError(
                "No interest by region widget available. Call build_payload() first."
            )
        request = self.interest_by_region_widget["request"]
        # Set resolution
        if self.geo == "" or (self.geo == "US" and resolution in ["DMA", "CITY", "REGION"]):
            request["resolution"] = resolution
        request["includeLowSearchVolumeGeos"] = inc_low_vol

        data = self._widget_data(INTEREST_BY_REGION_URL, self.interest_by_region_widget)
        return parse_regions(data, self.kw_list, inc_geo_code)

    def _http_related(self, widgets: List[Dict[str, Any]]) -> Dict[str, RelatedFrames]:
        return {
            _widget_keyword(widget): parse_related(self._widget_data(RELATED_QUERIES_URL, widget))
            for widget in widgets
        }

    def _http_related_topics(self) -> Dict[str, RelatedFrames]:
        if not self.related_topics_widget_list:
            if self.related_queries_widget_list:
                return {kw: {"top": None, "rising": None} for kw in self.kw_list}
            raise exceptions.ResponseError(
                "No related topics widgets available. Call build_payload() first."
            )
        return self._http_related(self.related_topics_widget_list)

    def _http_related_queries(self) -> Dict[str, RelatedFrames]:
        if not self.related_queries_widget_list:
            raise exceptions.ResponseError(
                "No related queries widgets available. Call build_payload() first."
            )
        related = self._http_related(self.related_queries_widget_list)
        return {
            kw: {name: None if df is None or df.empty else df for name, df in frames.items()}
            for kw, frames in related.items()
        }
