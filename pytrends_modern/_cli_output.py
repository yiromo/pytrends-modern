"""
Console output of the command-line interface

Data goes to stdout. Status messages go to stderr, so stdout can be piped.
"""

import sys
from contextlib import contextmanager
from typing import Iterable, Iterator, NoReturn, Optional, Sequence

import click
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from pytrends_modern.exceptions import PyTrendsPlusError

console = Console()
status = Console(stderr=True)


def error(msg: str) -> NoReturn:
    """Print error message and exit"""
    status.print(f"[bold red]Error:[/bold red] {escape(msg)}")
    sys.exit(1)


def success(msg: str) -> None:
    """Print success message"""
    status.print(f"[bold green]✓[/bold green] {escape(msg)}")


def info(msg: str) -> None:
    """Print info message"""
    status.print(f"[bold blue]ℹ[/bold blue] {escape(msg)}")


@contextmanager
def reported_errors() -> Iterator[None]:
    """Turn exceptions into an error message and exit code 1"""
    try:
        yield
    except PyTrendsPlusError as e:
        error(str(e))
    except Exception as e:
        error(f"Unexpected error: {str(e)}")


def print_table(title: str, columns: Sequence[str], rows: Iterable[Sequence[object]]) -> None:
    """Print rows as a table, showing cell text literally"""
    table = Table(title=escape(title))
    styles = ["cyan", "magenta", "green"]
    for position, column in enumerate(columns):
        table.add_column(escape(column), style=styles[min(position, len(styles) - 1)])
    for row in rows:
        table.add_row(*[escape(str(cell)) for cell in row])
    console.print(table)


def export_text(csv: str, json_text: str, output: Optional[str], format: str) -> bool:
    """
    Write CSV or JSON to a file or to stdout

    Args:
        csv: Data as CSV
        json_text: Data as JSON
        output: File path, '.json' selects JSON and anything else CSV
        format: Output format used without a file

    Returns:
        False if the caller should print a table instead

    Example:
        >>> export_text("a\\n1\\n", '[{"a":1}]', None, "csv")
        a
        1
        True
    """
    if output:
        with open(output, "w", encoding="utf-8", newline="") as f:
            f.write(json_text if output.endswith(".json") else csv)
        success(f"Data saved to {output}")
    elif format == "json":
        console.print_json(json_text)
    elif format == "csv":
        click.echo(csv.replace("\r\n", "\n"), nl=False)
    else:
        return False
    return True
