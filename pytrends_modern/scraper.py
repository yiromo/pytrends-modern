"""Google Trends Trending Now exports via Camoufox."""

import shutil
import tempfile
from pathlib import Path
from typing import Any, Optional, Union
from urllib.parse import urlencode

import pandas as pd

from . import exceptions
from .config import TRENDING_URL

_CATEGORIES = {
    "all": 0,
    "top": 0,
    "business": 3,
    "entertainment": 4,
    "health": 7,
    "science": 15,
    "sports": 17,
}
_SORTS = {
    "relevance": "Relevance",
    "title": "Title",
    "volume": "Search volume",
    "recency": "Recency",
}


class TrendsScraper:
    """Download Trending Now CSVs in a reusable, signed-out Camoufox browser."""

    def __init__(self, headless: bool = True, download_dir: Optional[str] = None):
        self.headless = headless
        self._manager: Any = None
        self._browser: Any = None
        self._temp: Optional["tempfile.TemporaryDirectory[str]"] = None
        self._owns_download_dir = download_dir is None
        if download_dir is None:
            self._new_temp_dir()
        else:
            self.download_dir = str(Path(download_dir).absolute())
            Path(self.download_dir).mkdir(parents=True, exist_ok=True)

    def _new_temp_dir(self) -> None:
        temp = tempfile.TemporaryDirectory(prefix="pytrends_")
        self._temp = temp
        self.download_dir = temp.name

    def _start(self) -> None:
        if self._browser is not None:
            if self._browser.is_connected():
                return
            self._close_browser()
        if self._owns_download_dir and self._temp is None:
            self._new_temp_dir()
        try:
            from camoufox.sync_api import Camoufox
        except ImportError as exc:
            raise exceptions.BrowserError(
                "Install pytrends-modern[browser] and run python -m camoufox fetch"
            ) from exc

        try:
            self._manager = Camoufox(headless=self.headless)
            self._browser = self._manager.__enter__()
        except Exception as exc:
            self._close_browser()
            raise exceptions.BrowserError(f"Could not start Camoufox: {exc}") from exc

    def trending_searches(
        self,
        geo: str = "US",
        hours: int = 24,
        category: str = "all",
        active_only: bool = False,
        sort_by: str = "relevance",
        return_df: bool = True,
    ) -> Union[pd.DataFrame, str]:
        """
        Get trending searches by scraping Google Trends

        Args:
            geo: Country code (US, GB, IN, etc.)
            hours: Time period in hours (4, 24, 48, 168)
            category: Category filter (all, sports, entertainment, etc.)
            active_only: Show only active trends
            sort_by: Sort criteria (relevance, title, volume, recency)
            return_df: Return DataFrame (True) or CSV path (False)

        Returns:
            DataFrame of trending searches or path to CSV file

        Raises:
            BrowserError: If browser automation fails
            DownloadError: If download fails

        Example:
            >>> scraper = TrendsScraper()
            >>> df = scraper.trending_searches(geo='US', hours=24)
            >>> print(df.head())
        """
        category = category.lower()
        if category not in _CATEGORIES or sort_by not in _SORTS or hours not in (4, 24, 48, 168):
            raise exceptions.InvalidParameterError("Invalid trending category, sort order or hours")

        params = {"geo": geo.upper(), "hl": "en-US", "hours": str(hours)}
        if _CATEGORIES[category]:
            params["category"] = str(_CATEGORIES[category])

        self._start()
        try:
            with self._browser.new_page(
                viewport={"width": 1600, "height": 1000}, accept_downloads=True
            ) as page:
                response = page.goto(
                    f"{TRENDING_URL}?{urlencode(params)}", wait_until="domcontentloaded"
                )
                if response is not None and response.status == 429:
                    raise exceptions.TooManyRequestsError("Google Trends rate limit reached")
                if response is not None and not response.ok:
                    raise exceptions.DownloadError(f"Google Trends returned HTTP {response.status}")

                page.locator("table tr:visible td").first.wait_for()
                if active_only:
                    page.get_by_role("button", name="All trends").click()
                    page.locator("[role=switch]:visible").click()
                    page.get_by_role("button", name="Active only").wait_for()
                    page.keyboard.press("Escape")
                if sort_by != "relevance":
                    page.get_by_role("button", name="By relevance").click()
                    page.get_by_role("menuitemradio", name=_SORTS[sort_by]).click()
                page.get_by_role("button", name="Export").click()
                with page.expect_download() as event:
                    page.locator('li[data-action="csv"]').click()
                source = event.value.path()
                if not source.stat().st_size:
                    raise exceptions.DownloadError("Google Trends returned an empty CSV")
                if return_df:
                    return pd.read_csv(source)

                with source.open("rb") as data, tempfile.NamedTemporaryFile(
                    dir=self.download_dir, prefix="trends_", suffix=".csv", delete=False
                ) as target:
                    shutil.copyfileobj(data, target)
                    return target.name
        except exceptions.PyTrendsPlusError:
            raise
        except Exception as exc:
            raise exceptions.DownloadError(f"Could not export Trending Now CSV: {exc}") from exc

    def today_searches(self, geo: str = "US", return_df: bool = True) -> Union[pd.DataFrame, str]:
        """
        Get today's trending searches (shortcut for 24 hour trends)

        Args:
            geo: Country code (US, GB, IN, etc.)
            return_df: Return DataFrame (True) or CSV path (False)

        Returns:
            DataFrame of today's trending searches

        Example:
            >>> scraper = TrendsScraper()
            >>> df = scraper.today_searches(geo='US')
        """
        return self.trending_searches(geo=geo, hours=24, return_df=return_df)

    def realtime_trending_searches(
        self, geo: str = "US", hours: int = 4, return_df: bool = True
    ) -> Union[pd.DataFrame, str]:
        """
        Get real-time trending searches (4 hour window)

        Args:
            geo: Country code (US, GB, IN, etc.)
            hours: Time period (default 4 for real-time)
            return_df: Return DataFrame (True) or CSV path (False)

        Returns:
            DataFrame of real-time trending searches

        Example:
            >>> scraper = TrendsScraper()
            >>> df = scraper.realtime_trending_searches(geo='US')
        """
        return self.trending_searches(geo=geo, hours=hours, return_df=return_df)

    def __enter__(self) -> "TrendsScraper":
        """Context manager support"""
        return self

    def __exit__(self, *exc_info: object) -> None:
        """Context manager cleanup"""
        self.close()

    def _close_browser(self) -> None:
        manager, self._manager = self._manager, None
        self._browser = None
        if manager is not None:
            manager.__exit__(None, None, None)

    def close(self) -> None:
        """Close the browser and remove only scraper-owned temporary files."""
        try:
            self._close_browser()
        finally:
            if self._temp is not None:
                self._temp.cleanup()
                self._temp = None

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass
