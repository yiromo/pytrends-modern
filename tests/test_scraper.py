import gc
import sys
from pathlib import Path
from unittest.mock import MagicMock, call
from urllib.parse import parse_qs, urlsplit

import pytest

from pytrends_modern import BrowserError, DownloadError, InvalidParameterError, TrendsScraper
from pytrends_modern.exceptions import TooManyRequestsError


@pytest.fixture
def export(monkeypatch, tmp_path):
    module = MagicMock()
    monkeypatch.setitem(sys.modules, "camoufox.sync_api", module)
    manager = module.Camoufox.return_value
    browser = manager.__enter__.return_value
    page = browser.new_page.return_value.__enter__.return_value
    page.goto.return_value = MagicMock(status=200, ok=True)
    source = tmp_path / "download"
    source.write_bytes("Trends,Search volume\nАлматы,100+\n".encode())
    page.expect_download.return_value.__enter__.return_value.value.path.return_value = source
    return module.Camoufox, browser, page, source


def test_daily_and_realtime_share_browser(export):
    launch, browser, page, _ = export
    with TrendsScraper(headless=False) as scraper:
        directory = Path(scraper.download_dir)
        assert scraper.today_searches("kz")["Trends"].tolist() == ["Алматы"]
        assert not list(directory.iterdir())
        saved = Path(scraper.realtime_trending_searches(return_df=False))
        assert saved.is_file() and saved.parent == directory
        assert saved.suffix == ".csv"
    scraper.close()
    assert not directory.exists()
    launch.assert_called_once_with(headless=False)
    launch.return_value.__exit__.assert_called_once()
    assert browser.new_page.return_value.__exit__.call_count == 2
    assert browser.new_page.call_args.kwargs["viewport"]["width"] == 1600
    urls = [urlsplit(c.args[0]) for c in page.goto.call_args_list]
    assert [parse_qs(url.query) for url in urls] == [
        {"geo": ["KZ"], "hours": ["24"], "hl": ["en-US"]},
        {"geo": ["US"], "hours": ["4"], "hl": ["en-US"]},
    ]
    assert page.expect_download.call_count == 2
    assert call('li[data-action="csv"]') in page.locator.call_args_list


def test_user_directory_and_existing_files_survive(export, tmp_path):
    _, _, _, source = export
    other = tmp_path / "existing.csv"
    other.write_bytes(b"unchanged")
    with TrendsScraper(download_dir=str(tmp_path)) as scraper:
        paths = {Path(scraper.today_searches(return_df=False)) for _ in range(2)}
    assert len(paths) == 2
    for path in paths:
        assert path.parent == tmp_path and path.read_bytes() == source.read_bytes()
    assert other.read_bytes() == b"unchanged"


@pytest.mark.parametrize(
    "order,label", [("volume", "Search volume"), ("title", "Title"), ("recency", "Recency")]
)
def test_export_filters(export, order, label):
    _, _, page, _ = export
    with TrendsScraper() as scraper:
        scraper.trending_searches(category="Sports", active_only=True, sort_by=order, hours=48)
    query = parse_qs(urlsplit(page.goto.call_args.args[0]).query)
    assert query["category"] == ["17"]
    assert query["hours"] == ["48"]
    assert call("button", name="Active only") in page.get_by_role.call_args_list
    assert call("menuitemradio", name=label) in page.get_by_role.call_args_list


@pytest.mark.parametrize("args", [{"hours": 8}, {"category": "invalid"}, {"sort_by": "invalid"}])
def test_invalid_filters_do_not_start_browser(export, args):
    launch, _, _, _ = export
    with TrendsScraper() as scraper, pytest.raises(InvalidParameterError):
        scraper.trending_searches(**args)
    launch.assert_not_called()


@pytest.mark.parametrize("status,error", [(429, TooManyRequestsError), (503, DownloadError)])
def test_http_failure_closes_page_and_browser(export, status, error):
    launch, browser, page, _ = export
    page.goto.return_value = MagicMock(status=status, ok=False)
    with pytest.raises(error), TrendsScraper() as scraper:
        scraper.today_searches()
    page.expect_download.assert_not_called()
    browser.new_page.return_value.__exit__.assert_called_once()
    launch.return_value.__exit__.assert_called_once()


def test_empty_and_failed_downloads(export, tmp_path):
    _, _, page, source = export
    source.write_bytes(b"")
    with TrendsScraper(download_dir=str(tmp_path)) as scraper:
        with pytest.raises(DownloadError, match="empty"):
            scraper.today_searches(return_df=False)
        page.expect_download.side_effect = TimeoutError("timed out")
        with pytest.raises(DownloadError, match="timed out"):
            scraper.today_searches()
    assert not list(tmp_path.glob("*.csv"))


def test_optional_browser_missing(monkeypatch):
    monkeypatch.setitem(sys.modules, "camoufox.sync_api", None)
    with TrendsScraper() as scraper, pytest.raises(BrowserError, match="camoufox fetch"):
        scraper.today_searches()


def test_browser_start_failure(export):
    launch, _, _, _ = export
    launch.return_value.__enter__.side_effect = RuntimeError("startup failed")
    with TrendsScraper() as scraper, pytest.raises(BrowserError, match="startup failed"):
        scraper.today_searches()
    launch.return_value.__exit__.assert_called_once()


def test_retry_and_reopen_with_temporary_downloads(export):
    launch, browser, _, _ = export
    launch.return_value.__enter__.side_effect = [RuntimeError("unavailable"), browser, browser]
    scraper = TrendsScraper()
    with scraper, pytest.raises(BrowserError):
        scraper.today_searches()
    with scraper:
        first = Path(scraper.today_searches(return_df=False))
        assert first.exists()
    assert not first.exists()
    with scraper:
        assert Path(scraper.today_searches(return_df=False)).exists()


def test_disconnect_preserves_earlier_files(export):
    launch, browser, _, _ = export
    browser.is_connected.return_value = False
    with TrendsScraper() as scraper:
        first = Path(scraper.today_searches(return_df=False))
        second = Path(scraper.today_searches(return_df=False))
        assert first.exists() and second.exists()
    assert launch.call_count == launch.return_value.__exit__.call_count == 2


def test_cleanup_even_if_browser_exit_raises(export):
    launch, _, _, _ = export
    scraper = TrendsScraper()
    directory = Path(scraper.download_dir)
    scraper.today_searches()
    launch.return_value.__exit__.side_effect = RuntimeError("already closed")
    del scraper
    gc.collect()
    launch.return_value.__exit__.assert_called_once()
    assert not directory.exists()


@pytest.mark.integration
def test_live_csv(tmp_path):
    pytest.importorskip("camoufox.sync_api")
    with TrendsScraper(download_dir=str(tmp_path)) as scraper:
        data = scraper.today_searches("KZ")
        assert not data.empty and "Trends" in data
        saved = Path(scraper.realtime_trending_searches("US", return_df=False))
    assert saved.is_file() and saved.stat().st_size > 0
