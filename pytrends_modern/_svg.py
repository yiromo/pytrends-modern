"""
Fallback parser for the interest over time chart rendered as SVG
"""

import re
from datetime import datetime, timedelta
from typing import Any, List, NamedTuple

import pandas as pd

from pytrends_modern._flow import Flow
from pytrends_modern.exceptions import ResponseError

_AXIS_DATE_FORMATS = ("%b %d, %Y", "%B %d, %Y", "%Y-%m-%d")
_TIMEFRAME_LENGTHS = {
    "now 1-H": timedelta(hours=1),
    "now 4-H": timedelta(hours=4),
    "now 1-d": timedelta(days=1),
    "now 7-d": timedelta(days=7),
    "today 1-m": timedelta(days=30),
    "today 3-m": timedelta(days=90),
    "today 12-m": timedelta(days=365),
    "today 5-y": timedelta(days=365 * 5),
}


class Chart(NamedTuple):
    """Raw chart geometry and axis labels read from the page"""

    path: str
    x: float
    y: float
    width: float
    height: float
    labels: List[str]


def read_chart(page: Any) -> Flow[Chart]:
    """
    Read the chart path, plot bounds and axis labels from the page

    Args:
        page: Playwright page showing the Explore chart

    Returns:
        Chart geometry

    Raises:
        ResponseError: If the page has no usable chart

    Example:
        >>> chart = run_sync(read_chart(page))
    """
    svg = page.locator("svg[aria-label]")
    if (yield svg.count()) == 0:
        raise ResponseError("No SVG chart found on page")

    path = yield svg.locator("path").first.get_attribute("d")
    if not path:
        raise ResponseError("SVG path has no d attribute")

    clip = svg.locator("clipPath rect").first
    x = float((yield clip.get_attribute("x")) or "30")
    y = float((yield clip.get_attribute("y")) or "17")
    width = float((yield clip.get_attribute("width")) or "839")
    height = float((yield clip.get_attribute("height")) or "186")

    labels = []
    for element in (yield svg.locator("text").all()):
        text = yield element.text_content()
        if text:
            labels.append(text.strip().replace("\u202a", "").replace("\u202c", ""))
    return Chart(path, x, y, width, height, labels)


def parse_axis_dates(labels: List[str]) -> List[datetime]:
    """
    Parse full-date x-axis labels from the SVG chart

    Time-only labels are deliberately not parsed: strptime would place
    them in 1900 and the caller then falls back to the configured timeframe.

    Args:
        labels: Axis label texts

    Returns:
        Sorted dates

    Example:
        >>> parse_axis_dates(["Jan 5, 2025", "50"])
        [datetime.datetime(2025, 1, 5, 0, 0)]
    """
    parsed: List[datetime] = []
    for label in labels:
        for fmt in _AXIS_DATE_FORMATS:
            try:
                parsed.append(datetime.strptime(label, fmt))
                break
            except ValueError:
                continue
    return sorted(parsed)


def timeframe_to_dates(timeframe: str, now: datetime) -> List[datetime]:
    """
    Convert a Google Trends timeframe to its start and end

    Args:
        timeframe: Relative timeframe or a 'YYYY-MM-DD YYYY-MM-DD' range
        now: End of a relative timeframe

    Returns:
        Start and end datetimes

    Example:
        >>> timeframe_to_dates("now 1-d", datetime(2025, 1, 2))[0]
        datetime.datetime(2025, 1, 1, 0, 0)
    """
    dates = parse_axis_dates(timeframe.split())
    if len(dates) == 2:
        return dates
    return [now - _TIMEFRAME_LENGTHS.get(timeframe, timedelta(days=30)), now]


def chart_to_frame(chart: Chart, keyword: str, timeframe: str, now: datetime) -> pd.DataFrame:
    """
    Map chart coordinates to dates and 0-100 values

    Args:
        chart: Chart geometry
        keyword: Name of the value column
        timeframe: Timeframe used when the axis has no full dates
        now: End of a relative timeframe

    Returns:
        DataFrame with date index, keyword column and isPartial column

    Raises:
        ResponseError: If the path has too few points

    Example:
        >>> chart = Chart("M0,10L10,0", 0, 0, 10, 10, [])
        >>> chart_to_frame(chart, "Python", "now 1-d", datetime(2025, 1, 2))["Python"].tolist()
        [0, 100]
    """
    coords = [float(v) for v in re.findall(r"[\d.]+", chart.path)]
    if len(coords) < 4:
        raise ResponseError("Too few coordinates in SVG path")

    dates = parse_axis_dates(chart.labels)
    if len(dates) < 2:
        dates = timeframe_to_dates(timeframe, now)
    start, span = dates[0], dates[-1] - dates[0]

    rows = []
    for x, y in zip(coords[::2], coords[1::2]):
        value = round((chart.y + chart.height - y) / chart.height * 100)
        rows.append(
            {
                "date": start + span * ((x - chart.x) / chart.width),
                keyword: max(0, min(100, value)),
                "isPartial": False,
            }
        )
    return pd.DataFrame(rows).set_index("date").sort_index()
