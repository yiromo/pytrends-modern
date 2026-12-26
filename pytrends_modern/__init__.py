"""
pytrends-modern: Modern Google Trends API
"""

__version__ = "0.3.1"
__author__ = "pytrends-modern contributors"
__license__ = "MITNC-1.0"

import importlib
from typing import TYPE_CHECKING, Any

from pytrends_modern.browser_config_camoufox import BrowserConfig
from pytrends_modern.exceptions import (
    BrowserError,
    ConfigurationError,
    DownloadError,
    InvalidParameterError,
    ResponseError,
    TooManyRequestsError,
)
from pytrends_modern.request import TrendReq
from pytrends_modern.request_async import AsyncTrendReq
from pytrends_modern.rss import TrendsRSS
from pytrends_modern.scraper import TrendsScraper

if TYPE_CHECKING:
    from pytrends_modern import camoufox_setup

__all__ = [
    "TrendReq",
    "AsyncTrendReq",
    "TrendsRSS",
    "TrendsScraper",
    "BrowserConfig",
    "camoufox_setup",
    "TooManyRequestsError",
    "ResponseError",
    "InvalidParameterError",
    "BrowserError",
    "DownloadError",
    "ConfigurationError",
]


def __getattr__(name: str) -> Any:
    if name == "camoufox_setup":
        return importlib.import_module("pytrends_modern.camoufox_setup")
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
