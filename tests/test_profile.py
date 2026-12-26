import io
import os
import stat
import sys
import tarfile
from unittest.mock import MagicMock, patch

import pytest

from pytrends_modern import camoufox_setup


@pytest.fixture
def profile(tmp_path):
    source = tmp_path / "source" / "profile"
    source.mkdir(parents=True)
    (source / "cookies.sqlite").write_text("session")
    return source


def make_archive(path, names, link=None):
    with tarfile.open(path, "w:gz") as tar:
        for name in names:
            member = tarfile.TarInfo(name)
            member.size = 1
            tar.addfile(member, io.BytesIO(b"x"))
        if link:
            member = tarfile.TarInfo(link)
            member.type, member.linkname = tarfile.SYMTYPE, "/etc/passwd"
            tar.addfile(member)
    return str(path)


def test_round_trip(profile, tmp_path):
    archive = str(tmp_path / "profile.tar.gz")
    target = tmp_path / "restored"
    target.mkdir()
    (target / "stale.sqlite-wal").write_text("old")
    assert camoufox_setup.export_profile(str(profile), archive)
    assert camoufox_setup.import_profile(archive, str(target))
    assert (target / "cookies.sqlite").read_text() == "session"
    assert not (target / "stale.sqlite-wal").exists()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions")
def test_exported_session_is_private(profile, tmp_path):
    archive = tmp_path / "profile.tar.gz"
    archive.write_text("old")
    archive.chmod(0o644)
    assert camoufox_setup.export_profile(str(profile), str(archive))
    assert stat.S_IMODE(archive.stat().st_mode) == 0o600
    assert sorted(os.listdir(tmp_path)) == ["profile.tar.gz", "source"]


@pytest.mark.parametrize("has_filter", [True, False])
@pytest.mark.parametrize("name", ["../../escaped", "/escaped", "profile/../../escaped"])
def test_import_rejects_paths_outside_profile(profile, tmp_path, monkeypatch, name, has_filter):
    if not has_filter:
        monkeypatch.delattr(tarfile, "data_filter", raising=False)
    archive = make_archive(tmp_path / "evil.tar.gz", ["profile/cookies.sqlite", name])
    assert not camoufox_setup.import_profile(archive, str(profile))
    assert (profile / "cookies.sqlite").read_text() == "session"
    assert not list(tmp_path.rglob("escaped"))


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks")
def test_import_skips_links(tmp_path):
    archive = make_archive(tmp_path / "p.tar.gz", ["profile/cookies.sqlite"], "profile/lock")
    target = tmp_path / "target" / "profile"
    assert camoufox_setup.import_profile(archive, str(target))
    assert os.listdir(target) == ["cookies.sqlite"]


def test_import_without_profile_keeps_existing(profile, tmp_path):
    archive = make_archive(tmp_path / "other.tar.gz", ["folder/readme"])
    assert not camoufox_setup.import_profile(archive, str(profile))
    assert not camoufox_setup.import_profile(str(tmp_path / "missing.tar.gz"), str(profile))
    assert (profile / "cookies.sqlite").exists()


def test_archive_without_root_folder(tmp_path):
    archive = make_archive(tmp_path / "flat.tar.gz", ["cookies.sqlite", "prefs.js"])
    target = tmp_path / "target" / "profile"
    assert camoufox_setup.import_profile(archive, str(target))
    assert sorted(os.listdir(target)) == ["cookies.sqlite", "prefs.js"]


def test_failed_export_leaves_nothing_behind(profile, tmp_path, monkeypatch):
    archive = tmp_path / "profile.tar.gz"
    archive.write_text("previous")
    monkeypatch.setattr(tarfile.TarFile, "add", MagicMock(side_effect=OSError("disk full")))
    assert camoufox_setup.export_profile(str(profile), str(archive)) is False
    assert archive.read_text() == "previous"
    assert sorted(os.listdir(tmp_path)) == ["profile.tar.gz", "source"]


def test_missing_profile(tmp_path):
    missing = str(tmp_path / "missing")
    assert camoufox_setup.is_profile_configured(missing) is False
    assert camoufox_setup.is_profile_configured(str(tmp_path)) is False
    assert camoufox_setup.export_profile(missing, str(tmp_path / "a.tar.gz")) is False
    assert camoufox_setup.clean_profile(missing) == 0
    assert os.listdir(tmp_path) == []


def test_clean_keeps_session(profile):
    (profile / "cache2").mkdir()
    (profile / "cache2" / "entry").write_text("12345")
    (profile / "places.sqlite").write_text("123")
    assert camoufox_setup.clean_profile(str(profile)) == 8
    assert os.listdir(profile) == ["cookies.sqlite"]


def test_command_line():
    with patch.object(camoufox_setup, "setup_profile", return_value=True) as setup:
        assert camoufox_setup.main([]) == 0
        setup.assert_called_once_with()
        assert camoufox_setup.main(["auto-signin", "-p", "x", "-e", "y", "--headless"]) == 0
        assert setup.call_args.kwargs["google_email"] == "y"
    with patch.object(camoufox_setup, "export_profile", return_value=False) as export:
        assert camoufox_setup.main(["export", "a.tar.gz"]) == 1
        export.assert_called_once_with(dest_path="a.tar.gz")


def test_module_runs_setup_without_command(tmp_path):
    import subprocess

    code = (
        "import runpy, sys, types;"
        "sys.modules['camoufox'] = types.ModuleType('camoufox');"
        "api = types.ModuleType('camoufox.sync_api'); api.Camoufox = None;"
        "sys.modules['camoufox.sync_api'] = api;"
        "sys.argv = ['camoufox_setup'];"
        "runpy.run_module('pytrends_modern.camoufox_setup', run_name='__main__')"
    )
    env = {**os.environ, "HOME": str(tmp_path), "USERPROFILE": str(tmp_path)}
    env["PYTHONIOENCODING"] = "utf-8"
    result = subprocess.run(
        [sys.executable, "-c", code],
        env=env,
        cwd=os.path.dirname(os.path.dirname(camoufox_setup.__file__)),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert "Profile directory" in result.stdout.decode("utf-8")
    assert "RuntimeWarning" not in result.stderr.decode("utf-8", "replace")
