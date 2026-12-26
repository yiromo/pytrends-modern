import math
from datetime import datetime

import pandas as pd
import pytest

from pytrends_modern.utils import (
    calculate_trend_momentum,
    detect_trend_spikes,
    export_to_multiple_formats,
    format_traffic_number,
    merge_trends_data,
    parse_timeframe,
    strip_jsonp_prefix,
)


@pytest.mark.parametrize("prefix", [")]}'", ")]}',", ")]}'\n", ")]}',\n", ""])
def test_jsonp_prefix(prefix):
    assert strip_jsonp_prefix(prefix + '{"a": ")]}\'"}') == '{"a": ")]}\'"}'
    assert strip_jsonp_prefix(prefix.encode() + b"[1]") == b"[1]"


def test_parse_timeframe():
    expected = (datetime(2023, 1, 1), datetime(2023, 12, 31))
    assert parse_timeframe("2023-01-01 2023-12-31") == expected
    for relative in ("today 12-m", "now 7-d", "all", "2023-01-01 later"):
        assert parse_timeframe(relative) is None


@pytest.mark.parametrize(
    "traffic,text", [(999, "999"), (1000, "1,000"), (999999, "999,999"), (1000000, "1,000,000+")]
)
def test_format_traffic(traffic, text):
    assert format_traffic_number(traffic) == text


def test_momentum_and_spikes():
    df = pd.DataFrame({"Python": [10, 10, 20, 100]})
    momentum = calculate_trend_momentum(df, "Python", window=2).tolist()
    assert all(math.isnan(value) for value in momentum[:2])
    assert momentum[2:] == pytest.approx([50.0, 300.0])
    assert detect_trend_spikes(df, "Python", threshold=1.0).index.tolist() == [3]
    for function in (calculate_trend_momentum, detect_trend_spikes):
        with pytest.raises(ValueError, match="Rust"):
            function(df, "Rust")


def test_merge():
    left, right = pd.DataFrame({"a": [1, 2]}), pd.DataFrame({"a": [3]}, index=[1])
    assert merge_trends_data([]).empty
    assert merge_trends_data([left, right], how="inner").to_dict("list") == {"a": [2], "a_dup": [3]}
    assert len(merge_trends_data([left, right])) == 2


def test_parquet_and_excel_can_be_read_back(tmp_path):
    pytest.importorskip("pyarrow")
    pytest.importorskip("openpyxl")
    df = pd.DataFrame({"a": [1, 2]})
    paths = export_to_multiple_formats(df, str(tmp_path / "t"), ["parquet", "xlsx"])
    assert pd.read_parquet(paths["parquet"])["a"].tolist() == [1, 2]
    assert pd.read_excel(paths["xlsx"])["a"].tolist() == [1, 2]


def test_export_formats(tmp_path):
    df = pd.DataFrame({"a": [1]})
    paths = export_to_multiple_formats(df, str(tmp_path / "t"), ["csv", "json", "unknown"])
    assert sorted(paths) == ["csv", "json"]
    assert (tmp_path / "t.json").read_text() == '[{"a":1}]'
