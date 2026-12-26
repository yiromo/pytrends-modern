import csv
import io
import json

import pandas as pd
import pytest

pytest.importorskip("click")
pytest.importorskip("rich")

from pytrends_modern import TrendReq, TrendsRSS, __version__
from pytrends_modern.cli import cli

TITLE = "A trend title that is longer than eighty columns so a console would wrap it, [b]twice[/b]"


@pytest.fixture
def run(monkeypatch, capsys):
    rows = [{"title": TITLE, "traffic": 200, "link": "https://example.com", "article_count": 0}]

    def get_trends(self, geo, output_format="dict", **kwargs):
        return rows if output_format == "dict" else pd.DataFrame(rows)

    dates = pd.DatetimeIndex(["2024-01-02"], name="date")
    timeline = pd.DataFrame({"Python": [7], "isPartial": [False]}, index=dates)
    regions = pd.DataFrame({"Python": [80]}, index=pd.Index(["Kazakhstan"], name="geoName"))
    monkeypatch.setattr(TrendReq, "_get_google_cookie", lambda self: {})
    payloads = []
    monkeypatch.setattr(TrendReq, "build_payload", lambda self, **kwargs: payloads.append(kwargs))
    monkeypatch.setattr(TrendReq, "interest_over_time", lambda self: timeline)
    monkeypatch.setattr(TrendReq, "interest_by_region", lambda self, resolution: regions)
    monkeypatch.setattr(TrendReq, "suggestions", lambda self, k: [{"title": "[/x]", "type": "T"}])
    monkeypatch.setattr(TrendReq, "trending_searches", lambda self, pn: pd.DataFrame(["Алматы"]))
    monkeypatch.setattr(TrendsRSS, "get_trends", get_trends)

    def invoke(*args):
        cli.main(list(args), standalone_mode=False)
        return capsys.readouterr().out

    invoke.payloads = payloads
    return invoke


def test_rss_csv_can_be_piped(run):
    rows = list(csv.DictReader(io.StringIO(run("rss", "--format", "csv"))))
    assert [row["title"] for row in rows] == [TITLE]


def test_rss_json_can_be_piped(run):
    assert json.loads(run("rss", "--format", "json"))[0]["title"] == TITLE


def test_interest_json_has_dates(run, tmp_path):
    assert json.loads(run("interest", "-k", "Python", "-f", "json"))[0]["date"][:4] == "2024"
    path = tmp_path / "out.json"
    run("interest", "-k", "Python", "-o", str(path))
    assert json.loads(path.read_text(encoding="utf-8"))[0]["date"][:10] == "2024-01-02"


def test_markup_in_results_is_printed_literally(run):
    assert "[/x]" in run("suggest", "-k", "x")


def test_tables_and_files(run, tmp_path):
    assert "2024-01-02" in run("interest", "-k", "Python")
    assert "Kazakhstan" in run("region", "-k", "Python", "-r", "region")
    assert "200" in run("rss")
    assert "Алматы" in run("trending")
    path = tmp_path / "out.csv"
    run("trending", "-o", str(path))
    assert path.read_text(encoding="utf-8").splitlines() == ["Алматы"]
    assert __version__ in run("--version")


def test_options_reach_the_client(run):
    run("interest", "-k", "a, b", "-t", "now 7-d", "-g", "KZ", "-c", "5", "-p", "news", "-f", "csv")
    run("region", "-k", "Python", "-g", "US")
    assert run.payloads == [
        {"kw_list": ["a", "b"], "timeframe": "now 7-d", "geo": "KZ", "cat": 5, "gprop": "news"},
        {"kw_list": ["Python"], "geo": "US"},
    ]


def test_errors_exit_with_code_1(run, monkeypatch):
    monkeypatch.setattr(TrendReq, "suggestions", lambda self, keyword: [])
    with pytest.raises(SystemExit) as error:
        run("suggest", "-k", "x")
    assert error.value.code == 1
