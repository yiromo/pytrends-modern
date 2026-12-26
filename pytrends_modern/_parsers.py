"""
Parsers for Google Trends widget responses, shared by every client
"""

from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import pandas as pd

from pytrends_modern.exceptions import ResponseError

RelatedFrames = Dict[str, Optional[pd.DataFrame]]
Column = Union[str, int, Tuple[str, ...]]

_PARSE_ERRORS = (AttributeError, IndexError, KeyError, TypeError, ValueError)


def _value_columns(values: pd.Series, names: Sequence[Column]) -> pd.DataFrame:
    frame = pd.DataFrame(values.tolist(), index=values.index).astype("int")
    frame.columns = pd.Index([*names, *range(len(names), frame.shape[1])], tupleize_cols=False)
    return frame


def parse_timeline(
    data: Dict[str, Any], keywords: Sequence[str], geos: Sequence[str] = ("",)
) -> pd.DataFrame:
    """
    Parse a multiline response (interest over time)

    Args:
        data: Parsed JSON response
        keywords: Keywords in request order
        geos: Locations in request order

    Returns:
        DataFrame with date index, one column per keyword and isPartial.
        Several locations produce (keyword, region) columns.

    Raises:
        ResponseError: If the response has an unexpected structure

    Example:
        >>> row = {"time": "1640995200", "value": [50]}
        >>> df = parse_timeline({"default": {"timelineData": [row]}}, ["Python"])
        >>> int(df["Python"].iloc[0])
        50
    """
    try:
        rows = data.get("default", {}).get("timelineData", [])
        if not rows:
            return pd.DataFrame()

        df = pd.DataFrame(rows)
        df["date"] = pd.to_datetime(df["time"].astype("float64"), unit="s")
        df = df.set_index("date").sort_index()

        names: List[Column] = [
            kw if len(geos) == 1 else (kw, geo) for kw in keywords for geo in geos
        ]
        result = _value_columns(df["value"], names)
        if "isPartial" in df:
            result["isPartial"] = df["isPartial"].map(lambda flag: str(flag).strip("[]") == "True")
        else:
            result["isPartial"] = False

        if len(geos) > 1:
            result.columns = pd.MultiIndex.from_tuples(
                [c if isinstance(c, tuple) else (c,) for c in result],
                names=["keyword", "region"],
            )
        return result
    except _PARSE_ERRORS as e:
        raise ResponseError(f"Failed to parse multiline response: {e}") from e


def parse_regions(
    data: Dict[str, Any], keywords: Sequence[str], inc_geo_code: bool = False
) -> pd.DataFrame:
    """
    Parse a comparedgeo response (interest by region)

    Args:
        data: Parsed JSON response
        keywords: Keywords in request order
        inc_geo_code: Include geographic codes in output

    Returns:
        DataFrame indexed by region name

    Raises:
        ResponseError: If the response has an unexpected structure

    Example:
        >>> row = {"geoCode": "US", "geoName": "United States", "value": [80]}
        >>> df = parse_regions({"default": {"geoMapData": [row]}}, ["Python"])
        >>> df.index.tolist()
        ['United States']
    """
    try:
        rows = data.get("default", {}).get("geoMapData", [])
        if not rows:
            return pd.DataFrame()

        df = pd.DataFrame(rows)
        geo_column = "geoCode" if "geoCode" in df.columns else "coordinates"
        df = df[["geoName", geo_column, "value"]].set_index("geoName").sort_index()

        result = _value_columns(df["value"], list(keywords))
        if inc_geo_code:
            result.insert(0, geo_column, df[geo_column])
        return result
    except _PARSE_ERRORS as e:
        raise ResponseError(f"Failed to parse comparedgeo response: {e}") from e


def _ranked_frame(ranked: List[Dict[str, Any]], position: int) -> Optional[pd.DataFrame]:
    if position >= len(ranked) or "rankedKeyword" not in ranked[position]:
        return None
    rows = ranked[position]["rankedKeyword"]
    if rows and "topic" in rows[0]:
        return pd.json_normalize(rows, sep="_")
    df = pd.DataFrame(rows)
    return df[["query", "value"]] if "query" in df.columns else df


def parse_related(data: Dict[str, Any]) -> RelatedFrames:
    """
    Parse a relatedsearches response (related queries or topics)

    Args:
        data: Parsed JSON response

    Returns:
        Dictionary with 'top' and 'rising' DataFrames, None where Google sent no list

    Raises:
        ResponseError: If the response has an unexpected structure

    Example:
        >>> parse_related({"default": {"rankedList": []}})
        {'top': None, 'rising': None}
    """
    try:
        ranked = data.get("default", {}).get("rankedList", [])
        return {"top": _ranked_frame(ranked, 0), "rising": _ranked_frame(ranked, 1)}
    except _PARSE_ERRORS as e:
        raise ResponseError(f"Failed to parse relatedsearches response: {e}") from e
