"""
Commands of the pytrends-modern command line
"""

import json
from typing import List, Literal, Optional, cast

import click

from pytrends_modern import TrendReq, TrendsRSS, __version__
from pytrends_modern._cli_output import error, export_text, info, print_table, reported_errors
from pytrends_modern._export import records_json
from pytrends_modern._rss_feed import trends_frame

_FORMATS = click.Choice(["csv", "json", "table"])
_RESOLUTIONS = click.Choice(["COUNTRY", "REGION", "CITY", "DMA"], case_sensitive=False)
Resolution = Literal["COUNTRY", "REGION", "CITY", "DMA"]


def _keywords(value: str) -> List[str]:
    keywords = [k.strip() for k in value.split(",")]
    if len(keywords) > 5:
        error("Maximum 5 keywords allowed")
    return keywords


@click.group()
@click.version_option(version=__version__, prog_name="pytrends-modern")
def cli() -> None:
    """
    pytrends-modern: Modern Google Trends API

    A next-generation library combining the best features from pytrends,
    trendspyg, and more. Get interest over time, by region, related topics,
    trending searches, and real-time RSS feeds.
    """


@cli.command()
@click.option("--keywords", "-k", required=True, help="Comma-separated keywords (max 5)")
@click.option("--timeframe", "-t", default="today 12-m", help='Time range (e.g., "today 12-m")')
@click.option("--geo", "-g", default="", help='Geographic location (e.g., "US", "GB")')
@click.option("--category", "-c", default=0, help="Category ID (0 for all)")
@click.option(
    "--property", "-p", default="", help='Property: "", "images", "news", "youtube", "froogle"'
)
@click.option("--output", "-o", type=click.Path(), help="Output file path (CSV, JSON)")
@click.option("--format", "-f", type=_FORMATS, default="table", help="Output format")
def interest(
    keywords: str,
    timeframe: str,
    geo: str,
    category: int,
    property: str,
    output: Optional[str],
    format: str,
) -> None:
    """
    Get interest over time for keywords

    Example:
        pytrends-modern interest -k "Python,JavaScript" -t "today 12-m"
    """
    with reported_errors():
        kw_list = _keywords(keywords)
        info(f"Fetching interest over time for: {', '.join(kw_list)}")
        pytrends = TrendReq()
        pytrends.build_payload(
            kw_list=kw_list, timeframe=timeframe, geo=geo, cat=category, gprop=property
        )
        df = pytrends.interest_over_time()
        if df.empty:
            error("No data returned. Try different keywords or timeframe.")
        df = df.drop(columns="isPartial", errors="ignore")

        if export_text(df.to_csv(), records_json(df) or "", output, format):
            return
        rows = [
            [str(date)[:10], *(int(row[kw]) for kw in kw_list)]
            for date, row in df.tail(10).iterrows()
        ]
        print_table(f"Interest Over Time: {', '.join(kw_list)}", ["Date", *kw_list], rows)
        info(f"Showing last {len(rows)} of {len(df)} data points")


@cli.command()
@click.option("--keywords", "-k", required=True, help="Comma-separated keywords")
@click.option("--geo", "-g", default="", help="Geographic location")
@click.option("--resolution", "-r", type=_RESOLUTIONS, default="COUNTRY", help="Map resolution")
@click.option("--output", "-o", type=click.Path(), help="Output file path")
@click.option("--format", "-f", type=_FORMATS, default="table")
def region(keywords: str, geo: str, resolution: str, output: Optional[str], format: str) -> None:
    """
    Get interest by region for keywords

    Example:
        pytrends-modern region -k "Python" -g "US" -r "REGION"
    """
    with reported_errors():
        kw_list = _keywords(keywords)
        info(f"Fetching interest by region for: {', '.join(kw_list)}")
        pytrends = TrendReq()
        pytrends.build_payload(kw_list=kw_list, geo=geo)
        df = pytrends.interest_by_region(resolution=cast(Resolution, resolution))
        if df.empty:
            error("No data returned")

        if export_text(df.to_csv(), df.to_json(orient="index"), output, format):
            return
        top = df.sort_values(by=kw_list[0], ascending=False).head(10)
        rows = [[name, *(int(row[kw]) for kw in kw_list)] for name, row in top.iterrows()]
        print_table(f"Interest by Region: {', '.join(kw_list)}", ["Region", *kw_list], rows)
        info(f"Showing top {len(rows)} of {len(df)} regions")


@cli.command()
@click.option("--geo", "-g", default="US", help="Country code (e.g., US, GB, CA)")
@click.option("--output", "-o", type=click.Path(), help="Output file path")
@click.option("--format", "-f", type=_FORMATS, default="table")
@click.option("--images/--no-images", default=True, help="Include images")
@click.option("--articles/--no-articles", default=True, help="Include articles")
def rss(geo: str, output: Optional[str], format: str, images: bool, articles: bool) -> None:
    """
    Get real-time trending searches from RSS feed (fast!)

    Example:
        pytrends-modern rss -g US
        pytrends-modern rss -g GB --format json -o trends.json
    """
    with reported_errors():
        info(f"Fetching RSS trends for {geo}...")
        trends = TrendsRSS().get_trends(
            geo=geo, output_format="dict", include_images=images, include_articles=articles
        )
        if not isinstance(trends, list) or not trends:
            error("No trends returned")

        csv = trends_frame(trends).to_csv(index=False)
        if export_text(csv, json.dumps(trends, indent=2, default=str), output, format):
            return
        columns = ["Title", "Traffic", "Articles"] if articles else ["Title", "Traffic"]
        rows = [
            [(t.get("title") or "N/A")[:60], t.get("traffic", "N/A"), t.get("article_count", 0)]
            for t in trends[:15]
        ]
        print_table(f"Trending Searches: {geo}", columns, [row[: len(columns)] for row in rows])
        info(f"Showing {len(rows)} of {len(trends)} trends")


@cli.command()
@click.option("--keyword", "-k", required=True, help="Keyword to get suggestions for")
def suggest(keyword: str) -> None:
    """
    Get keyword suggestions from Google Trends

    Example:
        pytrends-modern suggest -k "python"
    """
    with reported_errors():
        info(f"Getting suggestions for: {keyword}")
        suggestions = TrendReq().suggestions(keyword)
        if not suggestions:
            error("No suggestions found")
        rows = [[s.get("title", "N/A"), s.get("type", "N/A")] for s in suggestions[:10]]
        print_table(f"Suggestions for '{keyword}'", ["Title", "Type"], rows)


@cli.command()
@click.option("--country", "-c", default="united_states", help="Country name")
@click.option("--output", "-o", type=click.Path(), help="Output file path")
def trending(country: str, output: Optional[str]) -> None:
    """
    Get trending searches for a country

    Example:
        pytrends-modern trending -c united_states
    """
    with reported_errors():
        info(f"Getting trending searches for: {country}")
        df = TrendReq().trending_searches(pn=country)
        if df.empty:
            error("No trending searches found")

        csv = df.to_csv(index=False, header=False)
        if output and export_text(csv, records_json(df) or "", output, "csv"):
            return
        rows = list(enumerate(df.iloc[:, 0].head(20), 1))
        print_table(f"Trending Searches: {country}", ["#", "Search Term"], rows)
