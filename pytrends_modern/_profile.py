"""
Camoufox profile storage: location, cleanup, export and import
"""

import os
import shutil
import tarfile
import tempfile
from pathlib import PurePosixPath, PureWindowsPath
from typing import List, Optional


def get_default_profile_dir() -> str:
    """Get the default Camoufox profile directory"""
    return os.path.expanduser("~/.config/camoufox-pytrends-profile")


def is_profile_configured(profile_dir: Optional[str] = None) -> bool:
    """
    Check if Camoufox profile is configured (has Google login)

    Args:
        profile_dir: Custom profile directory, or None for default

    Returns:
        True if profile exists and appears configured
    """
    if profile_dir is None:
        profile_dir = get_default_profile_dir()
    else:
        profile_dir = os.path.expanduser(profile_dir)

    # Check if profile directory exists and has content
    if not os.path.exists(profile_dir):
        return False

    # Check if it has Firefox profile structure (indicates browser has been used)
    # Camoufox uses Firefox, so we check for common Firefox profile files
    profile_indicators = [
        "prefs.js",
        "cookies.sqlite",
        "storage",
    ]

    for indicator in profile_indicators:
        if os.path.exists(os.path.join(profile_dir, indicator)):
            return True

    return False


def clean_profile(profile_dir: Optional[str] = None) -> int:
    """
    Remove cache and non-essential data from the profile to reduce export size.
    Keeps only what's needed for Google login (cookies, prefs, storage).

    Args:
        profile_dir: Profile directory to clean, or None for default

    Returns:
        Number of bytes freed
    """
    if profile_dir is None:
        profile_dir = get_default_profile_dir()
    else:
        profile_dir = os.path.expanduser(profile_dir)

    if not os.path.exists(profile_dir):
        return 0

    # Directories to delete entirely (pure cache/junk, not needed for login)
    junk_dirs = [
        "cache2",
        "thumbnails",
        "startupCache",
        "crashes",
        "minidumps",
        "datareporting",
        "saved-telemetry-pings",
        "healthreport",
        "security_state",
        "shader-cache",
        "gmp-clearkey",
        "gmp-widevinecdm",
    ]

    # Files to delete (large but not needed for session)
    junk_files = [
        "places.sqlite",  # browsing history
        "favicons.sqlite",  # favicons cache
        "webappsstore.sqlite",  # web storage (non-login)
        "formhistory.sqlite",  # form history
    ]

    freed = 0

    for name in junk_dirs:
        path = os.path.join(profile_dir, name)
        if os.path.isdir(path):
            size = sum(
                os.path.getsize(os.path.join(dp, f))
                for dp, _, files in os.walk(path)
                for f in files
            )
            shutil.rmtree(path, ignore_errors=True)
            freed += size

    for name in junk_files:
        path = os.path.join(profile_dir, name)
        if os.path.isfile(path):
            freed += os.path.getsize(path)
            os.remove(path)

    return freed


def _write_private_archive(source_dir: str, dest_path: str) -> None:
    dest_path = os.path.abspath(dest_path)
    handle, partial = tempfile.mkstemp(dir=os.path.dirname(dest_path), suffix=".partial")
    try:
        with os.fdopen(handle, "wb") as raw, tarfile.open(fileobj=raw, mode="w:gz") as tar:
            tar.add(source_dir, arcname=os.path.basename(os.path.normpath(source_dir)))
        os.replace(partial, dest_path)
    except BaseException:
        os.remove(partial)
        raise


def _safe_members(tar: tarfile.TarFile) -> List[tarfile.TarInfo]:
    members = []
    for member in tar.getmembers():
        posix, windows = PurePosixPath(member.name), PureWindowsPath(member.name)
        if posix.is_absolute() or windows.anchor or ".." in windows.parts:
            raise ValueError(f"Archive entry points outside the profile: {member.name!r}")
        if member.isfile() or member.isdir():
            members.append(member)
    return members


def export_profile(
    source_dir: Optional[str] = None,
    dest_path: str = "./camoufox-profile.tar.gz",
    clean: bool = True,
) -> bool:
    """
    Export profile to a tar.gz file for portability (Docker, other machines, etc.)

    The archive holds Google session cookies, so only the current user can read it.

    Args:
        source_dir: Source profile directory, or None for default
        dest_path: Destination file path for the exported profile
        clean: Remove cache/history before exporting to reduce file size (default: True)

    Returns:
        True if export successful
    """
    if source_dir is None:
        source_dir = get_default_profile_dir()
    else:
        source_dir = os.path.expanduser(source_dir)

    if not is_profile_configured(source_dir):
        print(f"❌ Profile not configured at: {source_dir}")
        return False

    try:
        print(f"📦 Exporting profile from: {source_dir}")
        print(f"📁 To: {dest_path}")

        if clean:
            print("🧹 Cleaning cache and non-essential data...")
            freed = clean_profile(source_dir)
            print(f"   Freed: {freed / 1024 / 1024:.2f} MB")

        _write_private_archive(source_dir, dest_path)

        print("✅ Profile exported successfully!")
        print(f"📊 File size: {os.path.getsize(dest_path) / 1024 / 1024:.2f} MB")
        return True

    except Exception as e:
        print(f"❌ Export failed: {e}")
        return False


def import_profile(source_path: str, dest_dir: Optional[str] = None) -> bool:
    """
    Import profile from a tar.gz file (for Docker, other machines, etc.)

    Links and special files in the archive are skipped. An archive with entries
    outside its own root is rejected and the existing profile stays untouched.

    Args:
        source_path: Source tar.gz file path
        dest_dir: Destination profile directory, or None for default

    Returns:
        True if import successful
    """
    if dest_dir is None:
        dest_dir = get_default_profile_dir()
    else:
        dest_dir = os.path.expanduser(dest_dir)

    if not os.path.exists(source_path):
        print(f"❌ Source file not found: {source_path}")
        return False

    try:
        print(f"📦 Importing profile from: {source_path}")
        print(f"📁 To: {dest_dir}")

        parent = os.path.dirname(dest_dir)
        os.makedirs(parent, exist_ok=True)

        # Extract to a temp dir first: the tar's internal root directory no
        # longer has to match dest_dir's basename.
        with tempfile.TemporaryDirectory(dir=parent) as tmp:
            with tarfile.open(source_path, "r:gz") as tar:
                members = _safe_members(tar)
                if hasattr(tarfile, "data_filter"):
                    tar.extractall(path=tmp, members=members, filter="data")
                else:
                    tar.extractall(path=tmp, members=members)

            entries = os.listdir(tmp)
            if len(entries) == 1 and os.path.isdir(os.path.join(tmp, entries[0])):
                src_root = os.path.join(tmp, entries[0])
            else:
                src_root = tmp

            if not is_profile_configured(src_root):
                print(
                    "❌ Archive does not contain a Camoufox profile; existing profile left untouched"
                )
                return False

            # Replace, never merge: leftovers from a previous session (sqlite
            # -wal/-shm journals, locks) would survive a merge and clobber the
            # freshly imported databases on the next browser start.
            if os.path.exists(dest_dir):
                shutil.rmtree(dest_dir)
            if src_root == tmp:
                shutil.copytree(tmp, dest_dir)
            else:
                shutil.move(src_root, dest_dir)

        if is_profile_configured(dest_dir):
            print("✅ Profile imported successfully!")
            return True
        else:
            print("⚠️  Profile imported but may not be fully configured")
            return False

    except Exception as e:
        print(f"❌ Import failed: {e}")
        return False
