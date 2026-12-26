"""
Command-line interface for pytrends-modern
"""

import sys
from importlib.util import find_spec

CLI_AVAILABLE = all(find_spec(name) for name in ("click", "rich"))

if CLI_AVAILABLE:
    from pytrends_modern._cli_commands import cli


def main() -> None:
    """Main entry point for CLI"""
    if not CLI_AVAILABLE:
        print("Error: CLI dependencies not installed.")
        print("Install with: pip install pytrends-modern[cli]")
        sys.exit(1)

    cli()


if __name__ == "__main__":
    main()
