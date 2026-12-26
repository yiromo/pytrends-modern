"""
Parsing and formatting of the Google Trends RSS feed
"""

import json
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional, Union

import pandas as pd

from pytrends_modern.exceptions import DownloadError, InvalidParameterError

OutputFormat = Literal["dict", "json", "csv", "dataframe"]
Trends = Union[List[Dict[str, Any]], str, pd.DataFrame]


def _child_text(element: ET.Element, tag: str) -> Optional[str]:
    """Safely extract text from XML element"""
    elem = element.find(tag)
    return elem.text if elem is not None else None


def parse_feed(
    xml_content: str,
    include_images: bool = True,
    include_articles: bool = True,
    max_articles_per_trend: int = 5,
) -> List[Dict[str, Any]]:
    """
    Parse RSS XML feed into structured data

    Args:
        xml_content: Raw XML content
        include_images: Include trend images
        include_articles: Include news articles
        max_articles_per_trend: Maximum articles per trend

    Returns:
        List of trend dictionaries
    """
    try:
        root = ET.fromstring(xml_content)
    except ET.ParseError as e:
        raise DownloadError(f"Failed to parse RSS feed: {str(e)}")

    trends = []

    # Parse each item (trend)
    for item in root.findall(".//item"):
        trend_data: Dict[str, Any] = {}

        # Basic info
        trend_data["title"] = _child_text(item, "title")
        trend_data["description"] = _child_text(item, "description")
        trend_data["link"] = _child_text(item, "link")
        trend_data["pub_date"] = _child_text(item, "pubDate")

        # Parse pubDate to datetime
        if trend_data["pub_date"]:
            try:
                trend_data["pub_date_datetime"] = datetime.strptime(
                    trend_data["pub_date"], "%a, %d %b %Y %H:%M:%S %z"
                )
            except ValueError:
                trend_data["pub_date_datetime"] = None

        # Traffic volume (from ht:approx_traffic namespace)
        traffic_elem = item.find(".//{https://trends.google.com/trending/rss}approx_traffic")
        if traffic_elem is not None and traffic_elem.text:
            # Remove '+' and ',' from traffic string
            traffic_str = traffic_elem.text.replace("+", "").replace(",", "")
            try:
                trend_data["traffic"] = int(traffic_str)
            except ValueError:
                trend_data["traffic"] = traffic_elem.text
        else:
            trend_data["traffic"] = None

        # Image
        if include_images:
            picture_elem = item.find(".//{https://trends.google.com/trending/rss}picture")
            trend_data["picture"] = picture_elem.text if picture_elem is not None else None

        # News articles
        if include_articles:
            news_items = item.findall(".//{https://trends.google.com/trending/rss}news_item")
            articles = []

            for news_item in news_items[:max_articles_per_trend]:
                article: Dict[str, Any] = {}

                # Article title
                title_elem = news_item.find(
                    ".//{https://trends.google.com/trending/rss}news_item_title"
                )
                article["title"] = title_elem.text if title_elem is not None else None

                # Article URL
                url_elem = news_item.find(
                    ".//{https://trends.google.com/trending/rss}news_item_url"
                )
                article["url"] = url_elem.text if url_elem is not None else None

                # Article snippet
                snippet_elem = news_item.find(
                    ".//{https://trends.google.com/trending/rss}news_item_snippet"
                )
                article["snippet"] = snippet_elem.text if snippet_elem is not None else None

                # Article source
                source_elem = news_item.find(
                    ".//{https://trends.google.com/trending/rss}news_item_source"
                )
                article["source"] = source_elem.text if source_elem is not None else None

                articles.append(article)

            trend_data["articles"] = articles
            trend_data["article_count"] = len(articles)

        trends.append(trend_data)

    return trends


def trends_frame(trends: List[Dict[str, Any]]) -> pd.DataFrame:
    """
    Flatten trends into one row per trend

    Args:
        trends: List of trend dictionaries

    Returns:
        DataFrame with article counts instead of nested articles

    Example:
        >>> trends_frame([{"title": "Python"}])["title"].tolist()
        ['Python']
    """
    # Flatten nested articles for DataFrame
    flattened_trends = []
    for trend in trends:
        flat_trend = {
            "title": trend.get("title"),
            "description": trend.get("description"),
            "link": trend.get("link"),
            "pub_date": trend.get("pub_date"),
            "traffic": trend.get("traffic"),
            "picture": trend.get("picture"),
            "article_count": trend.get("article_count", 0),
        }
        flattened_trends.append(flat_trend)

    return pd.DataFrame(flattened_trends)


def format_trends(trends: List[Dict[str, Any]], output_format: OutputFormat) -> Trends:
    """
    Format trends data to specified output format

    Args:
        trends: List of trend dictionaries
        output_format: Desired output format

    Returns:
        Formatted data
    """
    if output_format == "dict":
        return trends

    elif output_format == "json":
        return json.dumps(trends, indent=2, default=str)

    elif output_format == "dataframe":
        return trends_frame(trends)

    elif output_format == "csv":
        # Convert to DataFrame then CSV
        return trends_frame(trends).to_csv(index=False)

    else:
        raise InvalidParameterError(
            f"Invalid output format '{output_format}'. "
            "Must be one of: 'dict', 'json', 'csv', 'dataframe'"
        )
