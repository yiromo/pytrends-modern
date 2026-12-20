import asyncio
import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from pytrends_modern import AsyncTrendReq, BrowserConfig, InvalidParameterError, TrendReq, TrendsRSS
from pytrends_modern.exceptions import BrowserError, TooManyRequestsError

FEED = """<rss><channel>
<item><title>Алматы</title></item>
<item><title>Python</title></item>
</channel></rss>"""


def test_trending_rss(monkeypatch):
    monkeypatch.setattr(TrendReq, "_get_google_cookie", lambda self: {})
    get = MagicMock(return_value=MagicMock(status_code=200, text=FEED))
    monkeypatch.setattr("requests.Session.get", get)
    client = TrendReq(timeout=(4, 8))
    assert client.trending_searches()[0].tolist() == ["Алматы", "Python"]
    assert get.call_args.args[0].endswith("geo=US")
    assert client.today_searches("kz").tolist() == ["Алматы", "Python"]
    assert get.call_args.args[0].endswith("geo=KZ")
    assert get.call_args.kwargs["timeout"] == (4, 8)
    assert TrendsRSS().get_available_geos()["KZ"] == "Kazakhstan"
    df = client.realtime_trending_searches("united_kingdom", count=1)
    assert get.call_args.args[0].endswith("geo=GB")
    assert df.to_dict("records") == [{"title": "Алматы"}]
    with pytest.raises(InvalidParameterError):
        client.realtime_trending_searches(cat="sports")
    assert get.call_count == 3


def test_async_browser_requests():
    async def check():
        client = AsyncTrendReq(BrowserConfig(persistent_context=False))
        client.browser_context = MagicMock()
        response = AsyncMock(status=200, ok=True)
        response.text.return_value = FEED
        get = client.browser_context.request.get = AsyncMock(return_value=response)
        df = await client.realtime_trending_searches(pn="KZ", count=1)
        assert df["title"].tolist() == ["Алматы"]
        assert get.call_args.args[0].endswith("geo=KZ")
        response.text.return_value = ")]}',\n" + '{"default":{"topics":[{"title":"Python"}]}}'
        assert await client.suggestions("a/b", hl="ru") == [{"title": "Python"}]
        assert get.call_args.args[0].endswith("a%2Fb?hl=ru")
        response.status = 429
        with pytest.raises(TooManyRequestsError):
            await client.suggestions("python")
        assert response.dispose.await_count == 3

    asyncio.run(check())


def test_temporary_browser():
    module = MagicMock()
    manager = module.Camoufox.return_value
    context = manager.__enter__.return_value.new_context.return_value
    context.pages = []
    with patch.dict(sys.modules, {"camoufox.sync_api": module}), pytest.warns(UserWarning):
        client = TrendReq(browser_config=BrowserConfig(persistent_context=False))
        try:
            assert "user_data_dir" not in module.Camoufox.call_args.kwargs
            assert client.browser_page is context.new_page.return_value
        finally:
            client._close_browser()
    manager.__exit__.assert_called_once()


def test_temporary_async_browser():
    async def check():
        module = MagicMock()
        manager = module.AsyncCamoufox.return_value
        browser = manager.__aenter__.return_value
        context = MagicMock(pages=[])
        browser.new_context = AsyncMock(return_value=context)
        context.new_page = AsyncMock(return_value=MagicMock())
        with patch.dict(sys.modules, {"camoufox.async_api": module}):
            async with AsyncTrendReq(BrowserConfig(persistent_context=False)) as client:
                assert "user_data_dir" not in module.AsyncCamoufox.call_args.kwargs
                assert client.browser_page is context.new_page.return_value
        manager.__aexit__.assert_awaited_once()

    asyncio.run(check())


def test_browser_closes_on_startup_failure():
    module = MagicMock()
    manager = module.Camoufox.return_value
    manager.__enter__.return_value.new_context.side_effect = RuntimeError("context failed")
    with patch.dict(sys.modules, {"camoufox.sync_api": module}), pytest.warns(UserWarning):
        with pytest.raises(BrowserError, match="context failed"):
            TrendReq(browser_config=BrowserConfig(persistent_context=False))
    manager.__exit__.assert_called_once()
