import asyncio
import sys
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fakes import WIDGETS, LoginPage, async_browser, query, sync_browser

from pytrends_modern import (
    AsyncTrendReq,
    BrowserConfig,
    BrowserError,
    ConfigurationError,
    InvalidParameterError,
    ResponseError,
    TrendReq,
    camoufox_setup,
)
from pytrends_modern._flow import run_async, run_sync
from pytrends_modern._svg import chart_to_frame, read_chart, timeframe_to_dates

pytestmark = pytest.mark.filterwarnings("ignore:Camoufox browser mode")
METHODS = ["interest_over_time", "interest_by_region", "related_topics", "related_queries"]
ANALYSIS = {"timeframe": "now 7-d", "geo": "KZ", "hl": "ru", "gprop": "youtube"}


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    for client in (TrendReq, AsyncTrendReq):
        monkeypatch.setattr(client, "_EXPLORE_WAIT_SECONDS", 0)
        monkeypatch.setattr(client, "_ANALYSIS_WAIT_SECONDS", 0)


def config(**options):
    return BrowserConfig(persistent_context=False, min_delay=0, max_delay=0, **options)


def run_client(is_async, action, responses=None, **options):
    module, page, visited = (async_browser if is_async else sync_browser)(responses)
    name = "camoufox.async_api" if is_async else "camoufox.sync_api"

    async def run():
        async with AsyncTrendReq(config(**options)) as client:
            client.kw_list = ["Python"]
            return [await call for call in action(client)]

    with patch.dict(sys.modules, {name: module}):
        if is_async:
            return asyncio.run(run()), visited
        with TrendReq(browser_config=config(**options)) as client:
            client.kw_list = ["Python"]
            return list(action(client)), visited


@pytest.mark.parametrize("is_async", [False, True])
def test_one_navigation_serves_every_method(is_async):
    results, visited = run_client(is_async, lambda c: (getattr(c, name)() for name in METHODS))
    timeline, regions, topics, queries = results
    assert timeline["Python"].tolist() == [50] and timeline["isPartial"].tolist() == [True]
    assert regions.loc["United States", "Python"] == 80
    assert topics["Python"]["rising"] is None
    assert queries["Python"]["top"]["query"].tolist() == ["q"]
    assert len(visited) == 1
    assert query(visited[0]) == {"date": "today 1-m", "q": "Python", "hl": "en-GB"}


@pytest.mark.parametrize("is_async", [False, True])
def test_analysis_shares_navigation_and_keeps_own_cache(is_async):
    def action(client):
        yield client.trending_analysis_merged(**ANALYSIS)
        yield client.trending_analysis_topics(**ANALYSIS)
        yield client.trending_analysis_queries(**ANALYSIS)
        yield client.related_queries()

    results, visited = run_client(is_async, action)
    assert results[0]["queries"]["top"]["value"].tolist() == [9]
    assert len(visited) == 2
    assert query(visited[0]) == {"date": "now 7-d", "geo": "KZ", "gprop": "youtube", "hl": "ru"}


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("name,loads", [("related_topics", 1), ("trending_analysis_topics", 2)])
def test_missing_responses_raise(is_async, name, loads):
    visited = []

    def action(client):
        visited.append(client)
        yield getattr(client, name)()

    with pytest.raises(ResponseError, match="Failed to capture"):
        run_client(is_async, action, responses={WIDGETS + "multiline": {"default": {}}})
    assert loads and visited


@pytest.mark.parametrize("is_async", [False, True])
def test_only_one_keyword(is_async):
    def action(client):
        client.kw_list = ["a", "b"]
        yield client.interest_over_time()

    with pytest.raises(InvalidParameterError, match="1 keyword"):
        run_client(is_async, action)


def test_payload_limits_and_defaults():
    module, _, visited = sync_browser()
    with patch.dict(sys.modules, {"camoufox.sync_api": module}):
        client = TrendReq(geo="KZ", browser_config=config(youtube=True, timeframe="today 12-m"))
    for options in ({"timeframe": ["now 1-d"]}, {"geo": ["US", "GB"]}):
        with pytest.raises(InvalidParameterError):
            client.build_payload(["Python"], **options)
    client.build_payload(["Python"])
    client.interest_over_time()
    assert query(visited[-1]) == {"geo": "KZ", "q": "Python", "gprop": "youtube", "hl": "en-GB"}
    client.build_payload(["Python"], geo="")
    client.interest_over_time()
    assert "geo" not in query(visited[-1])


@pytest.mark.parametrize("is_async", [False, True])
def test_sign_in(is_async):
    page = LoginPage(is_async)

    def sign_in(**kwargs):
        if is_async:
            return asyncio.run(camoufox_setup.auto_google_sign_in_async(page, "pw", **kwargs))
        return camoufox_setup.auto_google_sign_in(page, "pw", **kwargs)

    with pytest.raises(BrowserError, match="no account email"):
        sign_in()
    assert sign_in(email="user@example.com")
    assert page.filled == {"email": "user@example.com", "password": "pw"}
    page.filled.clear()
    assert sign_in() and page.filled == {}
    page.signed_in = page.accepts_password = False
    with pytest.raises(BrowserError, match="still present"):
        sign_in(email="user@example.com")


def test_launch_errors(monkeypatch, tmp_path):
    monkeypatch.delenv("GOOGLE_ACC_PASSWORD", raising=False)
    module, _, _ = sync_browser()
    with patch.dict(sys.modules, {"camoufox.sync_api": module}):
        with pytest.raises(ConfigurationError):
            TrendReq(browser_config=config(google_sign_in=True))
        with pytest.raises(BrowserError, match="not configured"):
            TrendReq(browser_config=BrowserConfig(user_data_dir=str(tmp_path)))
        with pytest.warns(DeprecationWarning):
            config(rotate_fingerprint=False)
    module.Camoufox.assert_not_called()
    with patch.dict(sys.modules, {"camoufox.sync_api": None}), pytest.raises(ImportError):
        TrendReq(browser_config=config())
    with pytest.raises(BrowserError, match="requires browser mode"):
        with patch.object(TrendReq, "_get_google_cookie", return_value={}):
            TrendReq().trending_analysis_topics()


def test_async_flow_throws_into_the_failing_call():
    async def fail():
        raise ValueError("inner")

    def flow():
        try:
            yield fail()
        except ValueError as e:
            return (yield str(e))

    assert asyncio.run(run_async(flow())) == "inner"


def svg_page(labels, is_async=False):
    wrap = (
        (lambda v: AsyncMock(return_value=v)) if is_async else (lambda v: MagicMock(return_value=v))
    )
    attributes = {"d": "M0,100L50,50L100,0", "x": "0", "y": "0", "width": "100", "height": "100"}
    element = MagicMock()
    element.first.get_attribute = MagicMock(side_effect=lambda name: wrap(attributes[name])())
    element.all = wrap([MagicMock(text_content=wrap(label)) for label in labels])
    svg = MagicMock(count=wrap(1), locator=MagicMock(return_value=element))
    return MagicMock(locator=MagicMock(return_value=svg))


@pytest.mark.parametrize("is_async", [False, True])
def test_chart_fallback(is_async):
    page = svg_page(["\u202aJan 1, 2025\u202c", "Jan 3, 2025", "50"], is_async)
    flow = read_chart(page)
    chart = asyncio.run(run_async(flow)) if is_async else run_sync(flow)
    df = chart_to_frame(chart, "Python", "today 1-m", datetime(2025, 6, 1))
    assert df["Python"].tolist() == [0, 50, 100]
    assert df.index.tolist() == [datetime(2025, 1, day) for day in (1, 2, 3)]


def test_chart_dates_without_labels():
    now = datetime(2025, 1, 31)
    assert timeframe_to_dates("today 1-m", now) == [datetime(2025, 1, 1), now]
    assert timeframe_to_dates("2024-01-01 2024-02-01", now)[1] == datetime(2024, 2, 1)
