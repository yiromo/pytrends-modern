"""
Interactive creation and check of a Camoufox profile
"""

import os
from typing import Optional

from pytrends_modern._profile import get_default_profile_dir, is_profile_configured
from pytrends_modern._signin import (
    auto_google_sign_in,
    resolve_google_email,
    resolve_google_password,
)


def setup_profile(
    profile_dir: Optional[str] = None,
    headless: bool = False,
    google_sign_in: bool = False,
    google_password: Optional[str] = None,
    google_email: Optional[str] = None,
) -> bool:
    """
    Interactive setup: Open browser for user to log in to Google

    Args:
        profile_dir: Custom profile directory, or None for default
        headless: Run in headless mode (not recommended for first setup)
        google_sign_in: Automatically sign in using provided password
        google_password: Google account password (falls back to GOOGLE_ACC_PASSWORD env var)
        google_email: Account email for the identifier page (falls back to GOOGLE_ACC_EMAIL env var)

    Returns:
        True if setup completed successfully

    Raises:
        ImportError: If Camoufox is not installed
    """
    try:
        from camoufox.sync_api import Camoufox
    except ImportError:
        raise ImportError(
            "Camoufox is required for browser mode. "
            "Install with: pip install pytrends-modern[browser]"
        )

    if profile_dir is None:
        profile_dir = get_default_profile_dir()
    else:
        profile_dir = os.path.expanduser(profile_dir)

    print("=" * 70)
    print("🔧 Camoufox Profile Setup for pytrends-modern")
    print("=" * 70)
    print(f"\n📁 Profile directory: {profile_dir}")

    resolved_password = resolve_google_password(google_password) if google_sign_in else None
    if google_sign_in and not resolved_password:
        print("\n❌ Error: google_sign_in=True but no password provided.")
        print("   Set google_password parameter or GOOGLE_ACC_PASSWORD env var.")
        return False

    if is_profile_configured(profile_dir):
        print("✓ Profile already exists")
        if google_sign_in:
            print("   Checking if Google session is still valid...")
        else:
            response = input("\nReconfigure profile? This will open the browser again (y/N): ")
            if response.lower() != "y":
                print("Setup cancelled.")
                return False

    if google_sign_in:
        print("\n🤖 Auto sign-in enabled")
        print("   Browser will sign in automatically using provided credentials.")
    else:
        print("\n📖 Instructions:")
        print("1. Browser will open to Google Trends")
        print("2. Log in to your Google account")
        print("3. Once logged in and page loads, press Enter here")
        print("4. Your login will be saved for future use")
        print("\n⚠️  IMPORTANT: Browser mode handles 1 keyword at a time (no comparisons)")
        print()
        input("Press Enter to open browser...")

    try:
        with Camoufox(
            persistent_context=True,
            user_data_dir=profile_dir,
            headless=headless,
            humanize=True,
            os="linux",
            geoip=False,
        ) as context:
            page = context.pages[0] if context.pages else context.new_page()

            print("\n🌐 Opening Google Trends...")

            # Navigate to Google Trends
            page.goto(
                "https://trends.google.com/trends/explore?q=Python&legacy&hl=en-GB",
                wait_until="networkidle",
                timeout=60000,
            )

            title = page.title()
            if "429" in title or "error" in title.lower():
                print(f"\n⚠️  Page title: {title}")
                print("   You may need to log in or solve a CAPTCHA")
            else:
                print(f"✓ Page loaded: {title}")

            if google_sign_in and resolved_password:
                try:
                    auto_google_sign_in(
                        page, resolved_password, email=resolve_google_email(google_email)
                    )
                    print("✅ Auto sign-in completed successfully")
                except Exception as e:
                    print(f"❌ Auto sign-in failed: {e}")
                    if headless:
                        print("   Manual login is not possible in headless mode.")
                        return False
                    print("   Falling back to manual login...")
                    google_sign_in = False

            if not google_sign_in:
                print("\n📋 Please:")
                print("   1. Log in to Google if not already logged in")
                print("   2. Make sure the page loads correctly")
                print("   3. Then come back here and press Enter")
                input("\nPress Enter when done (browser will close)...")

        # Verify profile was created
        if is_profile_configured(profile_dir):
            print("\n✅ SUCCESS! Profile configured successfully")
            print(f"📁 Profile saved to: {profile_dir}")
            print("\n💡 You can now use pytrends-modern with browser mode:")
            print("   from pytrends_modern import TrendReq, BrowserConfig")
            print("   config = BrowserConfig()")
            print("   pytrends = TrendReq(browser_config=config)")
            return True
        else:
            print("\n⚠️  Warning: Profile directory exists but may not be fully configured")
            print("   Try running setup again or check if browser saved data")
            return False

    except Exception as e:
        print(f"\n❌ Error during setup: {e}")
        return False


def test_profile(profile_dir: Optional[str] = None, headless: bool = False) -> bool:
    """
    Open the browser with the saved profile to verify it works.

    Args:
        profile_dir: Profile directory to test, or None for default
        headless: Run in headless mode

    Returns:
        True if browser opened successfully
    """
    try:
        from camoufox.sync_api import Camoufox
    except ImportError:
        raise ImportError(
            "Camoufox is required for browser mode. "
            "Install with: pip install pytrends-modern[browser]"
        )

    if profile_dir is None:
        profile_dir = get_default_profile_dir()
    else:
        profile_dir = os.path.expanduser(profile_dir)

    if not is_profile_configured(profile_dir):
        print(f"❌ No profile found at: {profile_dir}")
        print("   Run setup first: python -m pytrends_modern.camoufox_setup")
        return False

    print(f"🦊 Opening browser with profile: {profile_dir}")
    print("   Close the browser window when done.")

    try:
        with Camoufox(
            persistent_context=True,
            user_data_dir=profile_dir,
            headless=headless,
            humanize=True,
            geoip=False,
        ) as context:
            page = context.pages[0] if context.pages else context.new_page()
            page.goto("https://trends.google.com/", wait_until="domcontentloaded", timeout=30000)
            print(f"✅ Browser opened. Page title: {page.title()}")
            input("\nPress Enter to close the browser...")
        return True
    except Exception as e:
        print(f"❌ Error: {e}")
        return False
