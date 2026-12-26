import asyncio
import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fakes import LoginPage, sync_browser

from pytrends_modern import (
    AsyncTrendReq,
    BrowserConfig,
    BrowserError,
    ConfigurationError,
    TrendReq,
    camoufox_setup,
)

pytestmark = pytest.mark.filterwarnings("ignore:Camoufox browser mode")


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    for client in (TrendReq, AsyncTrendReq):
        monkeypatch.setattr(client, "_EXPLORE_WAIT_SECONDS", 0)


@pytest.fixture
def profile(tmp_path):
    (tmp_path / "cookies.sqlite").write_text("session")
    return str(tmp_path)


def config(**options):
    options.setdefault("persistent_context", False)
    return BrowserConfig(min_delay=0, max_delay=0, **options)


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("remembered", [False, True])
def test_sign_in(is_async, remembered):
    page = LoginPage(is_async, remembered)
    email = None if remembered else "user@example.com"
    if is_async:
        assert asyncio.run(camoufox_setup.auto_google_sign_in_async(page, "pw", email=email))
    else:
        assert camoufox_setup.auto_google_sign_in(page, "pw", email=email)
    assert page.signed_in
    expected = {"password": "pw"} if remembered else {"identifier": email, "password": "pw"}
    assert page.filled == expected


def test_sign_in_failures():
    with pytest.raises(BrowserError, match="no account email"):
        camoufox_setup.auto_google_sign_in(LoginPage(), "pw")
    page = LoginPage(remembered=True, accepts_password=False)
    with pytest.raises(BrowserError, match="still present"):
        camoufox_setup.auto_google_sign_in(page, "wrong")


def test_signed_in_page_is_left_alone():
    page = LoginPage()
    page.signed_in = True
    assert camoufox_setup.auto_google_sign_in(page, "pw")
    assert page.filled == {} and page.step == "trends"


@pytest.mark.parametrize("is_async", [False, True])
def test_expired_session_signs_in_and_reloads(profile, is_async):
    page = LoginPage(is_async, remembered=True)
    options = config(
        persistent_context=True, user_data_dir=profile, google_sign_in=True, google_password="pw"
    )
    context, module = MagicMock(pages=[page]), MagicMock()
    module.Camoufox.return_value.__enter__.return_value = context
    module.AsyncCamoufox.return_value.__aenter__ = AsyncMock(return_value=context)

    async def run_async_client():
        async with AsyncTrendReq(options) as client:
            client.kw_list = ["Python"]
            return await client.interest_over_time()

    modules = {"camoufox.sync_api": module, "camoufox.async_api": module}
    with patch.dict(sys.modules, modules):
        if is_async:
            df = asyncio.run(run_async_client())
        else:
            with TrendReq(browser_config=options) as client:
                client.kw_list = ["Python"]
                df = client.interest_over_time()
    assert df["Python"].tolist() == [50]
    assert page.signed_in and len(page.visited) == 2


def test_saved_profile_is_opened(profile):
    module, _, _ = sync_browser()
    session = module.Camoufox.return_value.__enter__.return_value
    session.pages = [MagicMock(name="restored page")]
    with patch.dict(sys.modules, {"camoufox.sync_api": module}):
        with TrendReq(
            browser_config=config(persistent_context=True, user_data_dir=profile)
        ) as client:
            assert client.browser_page is session.pages[0]
    session.new_context.assert_not_called()
    options = module.Camoufox.call_args.kwargs
    assert options["persistent_context"] is True and options["user_data_dir"] == profile


def test_launch_options():
    module, _, _ = sync_browser()
    prefs = BrowserConfig.DOCKER_GPU_PREFS
    options = config(
        headless="virtual",
        os="macos",
        humanize=False,
        proxy_server="http://proxy:1",
        proxy_username="user",
        custom_config={"a": 1},
        firefox_user_prefs=prefs,
    )
    with patch.dict(sys.modules, {"camoufox.sync_api": module}):
        TrendReq(browser_config=options).close()
    assert module.Camoufox.call_args.kwargs == {
        "persistent_context": False,
        "headless": "virtual",
        "humanize": False,
        "os": "macos",
        "geoip": True,
        "proxy": {"server": "http://proxy:1", "username": "user"},
        "config": {"a": 1},
        "firefox_user_prefs": prefs,
    }


def test_launch_errors(monkeypatch, tmp_path):
    monkeypatch.delenv("GOOGLE_ACC_PASSWORD", raising=False)
    module, _, _ = sync_browser()
    with patch.dict(sys.modules, {"camoufox.sync_api": module}):
        with pytest.raises(ConfigurationError):
            TrendReq(browser_config=config(google_sign_in=True))
        with pytest.raises(BrowserError, match="not configured"):
            TrendReq(browser_config=BrowserConfig(user_data_dir=str(tmp_path)))
        with pytest.warns(DeprecationWarning):
            config(rotate_fingerprint=False)
    module.Camoufox.assert_not_called()
    with patch.dict(sys.modules, {"camoufox.sync_api": None}), pytest.raises(ImportError):
        TrendReq(browser_config=config())
    with pytest.raises(BrowserError, match="requires browser mode"):
        with patch.object(TrendReq, "_get_google_cookie", return_value={}):
            TrendReq().trending_analysis_topics()
