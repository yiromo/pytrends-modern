"""
Camoufox setup and configuration helper for pytrends-modern

This module helps users set up their Google account login for browser mode.
"""

import argparse
import os
import sys
from typing import List, Optional

from pytrends_modern._profile import (
    clean_profile,
    export_profile,
    get_default_profile_dir,
    import_profile,
    is_profile_configured,
)
from pytrends_modern._profile_setup import setup_profile, test_profile
from pytrends_modern._signin import auto_google_sign_in, auto_google_sign_in_async

__all__ = [
    "auto_google_sign_in",
    "auto_google_sign_in_async",
    "clean_profile",
    "export_profile",
    "get_default_profile_dir",
    "import_profile",
    "is_profile_configured",
    "main",
    "print_profile_status",
    "setup_profile",
    "test_profile",
]


def print_profile_status(profile_dir: Optional[str] = None) -> None:
    """Print current profile configuration status"""
    if profile_dir is None:
        profile_dir = get_default_profile_dir()
    else:
        profile_dir = os.path.expanduser(profile_dir)

    print("=" * 70)
    print("🔍 Camoufox Profile Status")
    print("=" * 70)
    print(f"\n📁 Profile directory: {profile_dir}")

    if is_profile_configured(profile_dir):
        print("✅ Status: Configured")
        print("\n💡 Persistent session profile is ready to use with browser mode")
        print("\n🔒 An exported profile contains your Google session cookies.")
        print("   Keep it private and never commit or share it.")
    else:
        print("❌ Status: Not configured")
        print("\n💡 Anonymous usage needs no setup:")
        print("   BrowserConfig(persistent_context=False)")
        print("\n⚠️  To use a persistent logged-in session, run setup first:")
        print("   from pytrends_modern.camoufox_setup import setup_profile")
        print("   setup_profile()")
        print("\n   Or use the CLI:")
        print("   python -m pytrends_modern.camoufox_setup")

    print("=" * 70)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Camoufox profile setup for pytrends-modern. "
        "Runs the interactive setup when no command is given."
    )
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("setup", help="Interactive manual setup (default)")
    commands.add_parser("status", help="Check profile status")
    commands.add_parser("test", help="Open browser to test profile")
    commands.add_parser("clean", help="Remove cache/junk to free space")

    export = commands.add_parser("export", help="Export profile to tar.gz")
    export.add_argument(
        "path", nargs="?", default="./camoufox-profile.tar.gz", help="Destination path"
    )
    restore = commands.add_parser("import_profile", help="Import profile from tar.gz")
    restore.add_argument("path", help="Source tar.gz file")

    auto = commands.add_parser("auto-signin", help="Auto sign-in with Google password")
    auto.add_argument(
        "--password", "-p", help="Google password (or set GOOGLE_ACC_PASSWORD env var)"
    )
    auto.add_argument(
        "--email",
        "-e",
        help="Google account email for the identifier page (or set GOOGLE_ACC_EMAIL env var)",
    )
    auto.add_argument("--headless", action="store_true", help="Run in headless mode")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """
    Run the profile command line

    Args:
        argv: Arguments without the program name, or None for sys.argv

    Returns:
        Process exit code

    Example:
        >>> main(["status"])
        0
    """
    args = _build_parser().parse_args(argv)
    if args.command == "status":
        print_profile_status()
        return 0
    if args.command == "clean":
        print(f"🧹 Cleaned profile. Freed: {clean_profile() / 1024 / 1024:.2f} MB")
        return 0
    if args.command == "test":
        success = test_profile()
    elif args.command == "export":
        success = export_profile(dest_path=args.path)
    elif args.command == "import_profile":
        success = import_profile(args.path)
    elif args.command == "auto-signin":
        success = setup_profile(
            google_sign_in=True,
            google_password=args.password,
            google_email=args.email,
            headless=args.headless,
        )
    else:
        success = setup_profile()
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
