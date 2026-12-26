import json

import pandas as pd
import pytest

from pytrends_modern import (
    DownloadError,
    InvalidParameterError,
    ResponseError,
    TrendReq,
    TrendsRSS,
)
from pytrends_modern._parsers import parse_regions, parse_related, parse_timeline
from pytrends_modern._rss_feed import format_trends, parse_feed
from pytrends_modern.config import (
    GENERAL_URL,
    INTEREST_BY_REGION_URL,
    INTEREST_OVER_TIME_URL,
    RELATED_QUERIES_URL,
)

TOPIC = {"topic": {"mid": "/m/1", "title": "Python", "type": "Language"}, "value": 100}


def related_widget(kind, keyword):
    restriction = {"complexKeywordsRestriction": {"keyword": [{"value": keyword}]}}
    return {"id": kind, "token": kind, "request": {"restriction": restriction}}


@pytest.fixture
def client(monkeypatch):
    explore = {
        "widgets": [
            {"id": "geos_note"},
            {"id": "TITLE_0", "text": "Python"},
            {"id": "TIMESERIES", "token": "time", "request": {}},
            {"id": "GEO_MAP", "token": "geo", "request": {}},
            {"id": "GEO_MAP", "token": "second", "request": {}},
            related_widget("RELATED_TOPICS", "Python"),
            related_widget("RELATED_QUERIES", "Python"),
        ]
    }
    timeline = [
        {"time": "1641081600", "value": [60, 40], "isPartial": True},
        {"time": "1640995200", "value": [50, 30]},
    ]
    regions = [
        {"geoCode": "US", "geoName": "United States", "value": [80, 20]},
        {"geoCode": "KZ", "geoName": "Kazakhstan", "value": [70, 30]},
    ]
    sent = []

    def get_data(url, method="get", params=None):
        sent.append((url, params))
        if url == RELATED_QUERIES_URL:
            topics = params["token"] == "RELATED_TOPICS"
            rows = [TOPIC] if topics else [{"query": "q", "value": 9, "link": "/"}]
            return {"default": {"rankedList": [{"rankedKeyword": rows}, {"rankedKeyword": []}]}}
        return {
            GENERAL_URL: explore,
            INTEREST_OVER_TIME_URL: {"default": {"timelineData": timeline}},
            INTEREST_BY_REGION_URL: {"default": {"geoMapData": regions}},
        }[url]

    monkeypatch.setattr(TrendReq, "_get_google_cookie", lambda self: {})
    client = TrendReq()
    monkeypatch.setattr(client, "_get_data", get_data)
    client.sent = sent
    return client


def test_timeline(client):
    client.build_payload(["Python", "Rust"])
    df = client.interest_over_time()
    assert df.columns.tolist() == ["Python", "Rust", "isPartial"]
    assert df["Python"].tolist() == [50, 60]
    assert df["isPartial"].tolist() == [False, True]
    assert df.index.name == "date" and df.index[0] == pd.Timestamp("2022-01-01")


def test_timeline_for_several_locations(client):
    client.build_payload(["Python"], geo=["US", "GB"])
    df = client.interest_over_time()
    assert df[("Python", "GB")].tolist() == [30, 40]
    assert df.columns.names == ["keyword", "region"]


def test_timeframe_per_keyword(client):
    client.build_payload(["a", "b"], timeframe=["now 1-d", "now 7-d"])
    items = json.loads(client.token_payload["req"])["comparisonItem"]
    assert [item["time"] for item in items] == ["now 1-d", "now 7-d"]
    with pytest.raises(ValueError, match="Expected 2 timeframes"):
        client.build_payload(["a", "b"], timeframe=["now 1-d"])


def test_regions(client):
    client.build_payload(["Python", "Rust"], geo="US")
    df = client.interest_by_region("DMA", inc_low_vol=True, inc_geo_code=True)
    assert df.index.tolist() == ["Kazakhstan", "United States"]
    assert df.columns.tolist() == ["geoCode", "Python", "Rust"]
    params = client.sent[-1][1]
    assert params["token"] == "geo"
    assert json.loads(params["req"]) == {"resolution": "DMA", "includeLowSearchVolumeGeos": True}


def test_related(client):
    client.build_payload(["Python"])
    topics, queries = client.related_topics()["Python"], client.related_queries()["Python"]
    assert topics["top"]["topic_title"].tolist() == ["Python"] and topics["rising"].empty
    assert queries["top"].columns.tolist() == ["query", "value"] and queries["rising"] is None


@pytest.mark.parametrize("name", ["interest_over_time", "interest_by_region", "related_queries"])
def test_data_methods_need_payload(client, name):
    with pytest.raises(ResponseError, match="Call build_payload"):
        getattr(client, name)()


@pytest.mark.parametrize(
    "parse,data",
    [
        (lambda data: parse_timeline(data, ["a"]), {"default": {"timelineData": [{"x": 1}]}}),
        (lambda data: parse_regions(data, ["a"]), {"default": {"geoMapData": [{"x": 1}]}}),
        (parse_related, {"default": {"rankedList": [{"rankedKeyword": [1]}]}}),
    ],
)
def test_unexpected_structure_is_a_response_error(parse, data):
    with pytest.raises(ResponseError, match="Failed to parse"):
        parse(data)


def test_empty_responses():
    assert parse_timeline({}, ["a"]).empty and parse_regions({}, ["a"]).empty
    assert parse_related({}) == {"top": None, "rising": None}


def test_rss_feed_formats():
    ns = "https://trends.google.com/trending/rss"
    feed = f"""<rss xmlns:ht="{ns}"><channel><item><title>Python</title>
    <pubDate>Fri, 26 Dec 2025 12:00:00 +0000</pubDate>
    <ht:approx_traffic>2,000+</ht:approx_traffic><ht:picture>https://example.com/p</ht:picture>
    <ht:news_item><ht:news_item_title>News</ht:news_item_title></ht:news_item>
    </item></channel></rss>"""
    trends = parse_feed(feed)
    assert trends[0]["traffic"] == 2000 and trends[0]["articles"][0]["title"] == "News"
    assert trends[0]["pub_date_datetime"].year == 2025
    assert format_trends(trends, "dataframe")["article_count"].tolist() == [1]
    assert format_trends(trends, "csv").startswith("title,")
    assert json.loads(format_trends(trends, "json"))[0]["title"] == "Python"


def test_rss_errors():
    with pytest.raises(InvalidParameterError, match="Invalid output format"):
        format_trends([], "xml")
    with pytest.raises(DownloadError):
        parse_feed("<html>")
    rss = TrendsRSS()
    assert rss.get_trends_for_multiple_geos(["INVALID"]) == {"INVALID": []}
    assert rss.get_trends_for_multiple_geos(["INVALID"], "dataframe") == {"INVALID": None}
