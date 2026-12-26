import json
import sys
import warnings
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest
import requests
from fakes import LoginPage, query, sync_browser

from pytrends_modern import BrowserConfig, TooManyRequestsError, TrendReq, TrendsRSS
from pytrends_modern.config import CATEGORIES
from pytrends_modern.exceptions import PyTrendsPlusError
from pytrends_modern.utils import export_to_multiple_formats


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(TrendReq, "_get_google_cookie", lambda self: {})
    return TrendReq()


def open_client(module, monkeypatch, **config):
    monkeypatch.setitem(sys.modules, "camoufox.sync_api", module)
    monkeypatch.setattr(TrendReq, "_EXPLORE_WAIT_SECONDS", 0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return TrendReq(
            browser_config=BrowserConfig(
                persistent_context=False, min_delay=0, max_delay=0, **config
            )
        )


def http_response(status=200, body=b'{"default":{"topics":[]}}'):
    response = requests.Response()
    response.status_code = status
    response.headers["Content-Type"] = "application/json"
    response._content = body
    return response


def test_failed_build_payload_does_not_return_previous_keyword(client, monkeypatch):
    def get_data(url, **kwargs):
        if url.endswith("/explore"):
            if "Rust" in kwargs["params"]["req"]:
                raise TooManyRequestsError("429")
            return {"widgets": [{"id": "TIMESERIES", "request": {}, "token": "t"}]}
        return {"default": {"timelineData": [{"time": "1640995200", "value": [50]}]}}

    monkeypatch.setattr(client, "_get_data", get_data)
    client.build_payload(["Python"])
    assert client.interest_over_time()["Python"].tolist() == [50]
    with pytest.raises(TooManyRequestsError):
        client.build_payload(["Rust"])
    with pytest.raises(PyTrendsPlusError):
        client.interest_over_time()


def test_geo_does_not_stick_between_payloads(client, monkeypatch):
    monkeypatch.setattr(client, "_get_data", lambda **kwargs: {"widgets": []})
    client.build_payload(["Python"], geo="US")
    client.build_payload(["Python"])
    assert json.loads(client.token_payload["req"])["comparisonItem"][0]["geo"] == ""


def test_browser_mode_uses_payload_settings(monkeypatch):
    module, _, visited = sync_browser()
    client = open_client(module, monkeypatch)
    client.build_payload(["Python"], timeframe="today 5-y", geo="US", gprop="youtube", cat=5)
    client.interest_over_time()
    sent = query(visited[-1])
    assert (sent.get("date"), sent.get("geo")) == ("today 5-y", "US")
    assert (sent.get("gprop"), sent.get("cat")) == ("youtube", "5")


def test_browser_cache_follows_config_changes(monkeypatch):
    module, _, visited = sync_browser()
    client = open_client(module, monkeypatch)
    client.kw_list = ["Python"]
    client.interest_over_time()
    client.browser_config.timeframe = "now 7-d"
    client.interest_over_time()
    assert query(visited[-1])["date"] == "now 7-d"


def test_browser_mode_never_bypasses_browser_proxy(monkeypatch):
    module, _, _ = sync_browser()
    client = open_client(module, monkeypatch, proxy_server="http://proxy:1")
    response = client.browser_context.request.get.return_value
    response.status, response.ok = 200, True
    response.text.return_value = ")]}'\n" + '{"default":{"topics":[{"title":"Python"}]}}'
    direct = MagicMock(return_value=http_response())
    monkeypatch.setattr("requests.Session.get", direct)
    assert client.suggestions("python") == [{"title": "Python"}]
    response.text.return_value = "<rss><channel><item><title>x</title></item></channel></rss>"
    assert client.today_searches("KZ").tolist() == ["x"]
    direct.assert_not_called()
    urls = [call.args[0] for call in client.browser_context.request.get.call_args_list]
    assert ["autocomplete/python?hl=en-US" in urls[0], "geo=KZ" in urls[1]] == [True, True]


@pytest.mark.parametrize("geo", ["UA", "TW", "PK"])
def test_rss_accepts_countries_google_serves(monkeypatch, geo):
    feed = "<rss><channel><item><title>x</title></item></channel></rss>"
    monkeypatch.setattr("requests.get", lambda url, **kwargs: MagicMock(text=feed))
    assert TrendsRSS().get_trends(geo)[0]["title"] == "x"


def test_json_export_keeps_dates(tmp_path):
    df = pd.DataFrame({"Python": [1]}, index=pd.DatetimeIndex(["2024-01-02"], name="date"))
    path = export_to_multiple_formats(df, str(tmp_path / "trends"), ["json"])["json"]
    with open(path) as f:
        assert json.load(f)[0]["date"].startswith("2024-01-02")


def test_proxy_changes_after_rate_limit(client, monkeypatch):
    client.proxies = ["http://p1", "http://p2"]
    used = []

    def get(session, url, **kwargs):
        used.append(session.proxies["https"])
        return http_response(429)

    monkeypatch.setattr("requests.Session.get", get)
    for _ in range(2):
        with pytest.raises(TooManyRequestsError):
            client.suggestions("python")
    assert used == ["http://p1", "http://p2"]


def test_caller_arguments_are_not_modified():
    args, proxies = {"headers": {"X-Test": "1"}}, ["http://bad", "http://p2"]
    error = requests.exceptions.ProxyError("down")
    with patch("requests.get", side_effect=error), patch("time.sleep"):
        with pytest.raises(PyTrendsPlusError):
            TrendReq(requests_args=args, proxies=proxies)
    assert proxies == ["http://bad", "http://p2"]
    with patch("requests.get", side_effect=OSError), patch("time.sleep"):
        TrendReq(requests_args=args)
    assert args == {"headers": {"X-Test": "1"}}


def test_warnings_do_not_go_to_stdout(capsys):
    with patch("requests.get", side_effect=OSError("offline")), patch("time.sleep"):
        TrendReq()
    assert capsys.readouterr().out == ""


def test_cookie_and_requests_share_user_agent():
    seen = []

    def get(url, headers, **kwargs):
        seen.append(headers["User-Agent"])
        return requests.Response()

    with patch("requests.get", get), patch("time.sleep"):
        for _ in range(20):
            assert TrendReq().headers["User-Agent"] == seen[-1]


@pytest.mark.parametrize("query_text", ["python", "topic sentence"])
def test_query_text_does_not_change_columns(client, monkeypatch, query_text):
    row = {"query": query_text, "value": 9, "formattedValue": "9", "link": "/"}
    data = {"default": {"rankedList": [{"rankedKeyword": [row]}]}}
    source = "https://trends.google.com/trends/api/widgetdata/relatedsearches"
    module, _, _ = sync_browser({source + '?req={"keywordType":"QUERY"}': data})
    browser_client = open_client(module, monkeypatch)
    browser_client.kw_list = ["x"]
    top = browser_client.related_queries()["x"]["top"]
    assert list(top.columns) == ["query", "value"]


def test_email_from_environment_reaches_sign_in(monkeypatch):
    page = LoginPage()
    module = MagicMock()
    context = module.Camoufox.return_value.__enter__.return_value.new_context.return_value
    context.pages = [page]
    monkeypatch.setenv("GOOGLE_ACC_EMAIL", "user@example.com")
    with patch("time.sleep"):
        open_client(module, monkeypatch, google_sign_in=True, google_password="secret")
    assert page.filled == {"identifier": "user@example.com", "password": "secret"}


def test_client_closes_browser(monkeypatch):
    module, _, _ = sync_browser()
    with open_client(module, monkeypatch) as client:
        assert client.browser_page is not None
    module.Camoufox.return_value.__exit__.assert_called_once()


def test_business_category_matches_google():
    assert CATEGORIES["business_industrial"] == 12
