"""
DataFrame export helpers
"""

import logging
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)


def records_json(df: pd.DataFrame, path: Optional[str] = None) -> Optional[str]:
    """
    Convert a DataFrame to JSON records that keep a meaningful index

    Args:
        df: DataFrame to convert
        path: File to write, or None to return the text

    Returns:
        JSON text, or None when written to a file

    Example:
        >>> df = pd.DataFrame({"Python": [1]}, index=pd.Index(["US"], name="geoName"))
        >>> records_json(df)
        '[{"geoName":"US","Python":1}]'
    """
    if not isinstance(df.index, pd.RangeIndex):
        df = df.reset_index()
    text: Optional[str] = df.to_json(path, orient="records", date_format="iso")
    return text


def export_to_multiple_formats(
    df: pd.DataFrame, base_path: str, formats: list = ["csv", "json", "parquet"]
) -> dict:
    """
    Export DataFrame to multiple formats

    Args:
        df: DataFrame to export
        base_path: Base path without extension (e.g., "trends")
        formats: List of formats to export to

    Returns:
        Dictionary mapping format to file path

    Example:
        >>> df = pytrends.interest_over_time()
        >>> paths = export_to_multiple_formats(df, "my_trends")
        >>> print(paths)
        {'csv': 'my_trends.csv', 'json': 'my_trends.json', ...}
    """
    results = {}

    for fmt in formats:
        path = f"{base_path}.{fmt}"

        if fmt == "csv":
            df.to_csv(path)
        elif fmt == "json":
            records_json(df, path)
        elif fmt == "parquet":
            try:
                df.to_parquet(path)
            except ImportError:
                logger.warning("pyarrow not installed, skipping parquet export")
                continue
        elif fmt == "excel" or fmt == "xlsx":
            try:
                df.to_excel(path)
            except ImportError:
                logger.warning("openpyxl not installed, skipping Excel export")
                continue
        else:
            logger.warning("Unknown format %r, skipping", fmt)
            continue

        results[fmt] = path

    return results
