import json
import threading
from collections import Counter
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest

from pytrends_modern import ResponseError, TooManyRequestsError, TrendReq, _http, _widgets

WIDGET = {"id": "TIMESERIES", "token": "secret-token", "request": {"time": "x"}}
TIMELINE = {"default": {"timelineData": [{"time": "1640995200", "value": [42]}]}}


class Trends(BaseHTTPRequestHandler):
    def reply(self):
        url = urlsplit(self.path)
        self.server.requests.append((self.command, url.path, parse_qs(url.query), self.headers))
        self.server.hits[url.path] += 1
        planned = self.server.statuses.get(url.path, [])
        status = planned.pop(0) if planned else 200
        body = {"/api/explore": {"widgets": [WIDGET]}, "/api/multiline": TIMELINE}.get(url.path)
        self.send_response(status)
        if url.path == "/":
            self.send_header("Set-Cookie", "OTHER=1; Path=/")
            self.send_header("Set-Cookie", "NID=cookie-value; Path=/")
        self.send_header("Content-Type", self.server.content_type)
        self.end_headers()
        self.wfile.write(b")]}',\n" + json.dumps(body).encode())

    do_GET = do_POST = reply

    def log_message(self, *args):
        pass


@pytest.fixture
def server(monkeypatch):
    server = HTTPServer(("127.0.0.1", 0), Trends)
    server.requests, server.hits, server.statuses = [], Counter(), {}
    server.content_type = "application/json; charset=utf-8"
    base = f"http://127.0.0.1:{server.server_port}"
    monkeypatch.setattr(_http, "BASE_TRENDS_URL", base)
    monkeypatch.setattr(_widgets, "GENERAL_URL", base + "/api/explore")
    monkeypatch.setattr(_widgets, "INTEREST_OVER_TIME_URL", base + "/api/multiline")
    for name in ("http_proxy", "HTTP_PROXY", "all_proxy", "ALL_PROXY"):
        monkeypatch.delenv(name, raising=False)
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def test_full_request_sequence(server):
    client = TrendReq(hl="de-DE", tz=-60, requests_args={"headers": {"X-Test": "1"}})
    assert client.cookies == {"NID": "cookie-value"}
    client.build_payload(["Python"], timeframe="now 7-d", geo="KZ", cat=5, gprop="news")
    assert client.interest_over_time()["Python"].tolist() == [42]

    cookie, explore, multiline = server.requests
    assert cookie[2] == {"geo": ["DE"]}
    assert explore[0] == "POST" and multiline[0] == "GET"
    assert json.loads(explore[2]["req"][0]) == {
        "comparisonItem": [{"keyword": "Python", "time": "now 7-d", "geo": "KZ"}],
        "category": 5,
        "property": "news",
    }
    assert multiline[2] == {"req": ['{"time": "x"}'], "token": ["secret-token"], "tz": ["-60"]}
    for request in (explore, multiline):
        assert request[3]["Cookie"] == "NID=cookie-value"
        assert request[3]["User-Agent"] == cookie[3]["User-Agent"]
        assert request[3]["X-Test"] == "1" and request[3]["accept-language"] == "de-DE"


def test_retries_then_succeeds(server):
    server.statuses["/api/explore"] = [429, 502]
    client = TrendReq(retries=3, backoff_factor=0)
    client.build_payload(["Python"])
    assert server.hits["/api/explore"] == 3


@pytest.mark.parametrize("status,error", [(429, TooManyRequestsError), (404, ResponseError)])
def test_error_status(server, status, error):
    server.statuses["/api/explore"] = [status] * 5
    with pytest.raises(error) as caught:
        TrendReq(retries=1, backoff_factor=0).build_payload(["Python"])
    assert type(caught.value) is error and caught.value.response.status_code == status
    assert server.hits["/api/explore"] == (2 if status == 429 else 1)


def test_html_instead_of_json(server):
    server.content_type = "text/html"
    with pytest.raises(ResponseError, match="status code 200"):
        TrendReq().build_payload(["Python"])
