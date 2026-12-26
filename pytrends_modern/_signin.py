"""
Automated Google sign-in shared by the sync and async clients
"""

import os
from typing import Any, Optional, Tuple

from pytrends_modern._flow import Flow, run_async, run_sync
from pytrends_modern.exceptions import BrowserError

SIGN_IN_LABELS = ("Sign in", "Anmelden", "Войти")
NEXT_LABELS = ("Next", "Weiter", "Далее")
EMAIL_SELECTORS = ("#identifierId", 'input[type="email"]', 'input[name="identifier"]')
IDENTIFIER_INPUT_SELECTOR = ", ".join(EMAIL_SELECTORS)

_DIALOG_XPATH = "/html/body/div[2]/div[1]/div[1]/div[2]/c-wiz/main"
_SIGN_IN_XPATH = "xpath=/html/body/div[3]/header/div[2]/div[3]/div[1]/a"
_ACCOUNT_XPATH = f"xpath={_DIALOG_XPATH}/div[2]/div/div/div/span/section/div/div/div/div/ul/li[1]"
_PASSWORD_XPATH = (
    f"xpath={_DIALOG_XPATH}/div[2]/div/div/div/span/section[2]/div/div/div[1]"
    "/div[1]/div/div/div/div/div[1]/div/div[1]/input"
)
_NEXT_XPATH = f"xpath={_DIALOG_XPATH}/div[3]/div/div[1]/div/div/button/span"


def resolve_google_password(config_password: Optional[str] = None) -> Optional[str]:
    """Resolve Google password from config param or environment variable."""
    return config_password or os.environ.get("GOOGLE_ACC_PASSWORD")


def resolve_google_email(config_email: Optional[str] = None) -> Optional[str]:
    """Resolve Google account email from config param or environment variable."""
    return config_email or os.environ.get("GOOGLE_ACC_EMAIL")


def _find_labelled_link(page: Any, label: str) -> Flow[Any]:
    try:
        links = page.locator(f'a[aria-label="{label}"]')
        if (yield links.count()) > 0 and (yield links.first.is_visible()):
            return links.first
    except Exception:
        pass
    return None


def find_sign_in_button(page: Any) -> Flow[bool]:
    """
    Check if a 'Sign in' link is present on the page

    Looks for English, German and Russian aria-labels first and falls back to
    the position of the link in the page header.

    Args:
        page: Playwright page

    Returns:
        True if the sign-in link was found

    Example:
        >>> signed_out = run_sync(find_sign_in_button(page))
    """
    for label in SIGN_IN_LABELS:
        if (yield from _find_labelled_link(page, label)) is not None:
            return True

    try:
        link = page.locator(_SIGN_IN_XPATH)
        if (yield link.count()) > 0:
            text = yield link.first.text_content()
            return any(label.lower() in (text or "").lower() for label in SIGN_IN_LABELS)
    except Exception:
        pass
    return False


def _click_sign_in_button(page: Any) -> Flow[bool]:
    for label in SIGN_IN_LABELS:
        link = yield from _find_labelled_link(page, label)
        if link is not None:
            try:
                yield link.click()
                return True
            except Exception:
                pass

    try:
        link = page.locator(_SIGN_IN_XPATH)
        if (yield link.count()) > 0:
            yield link.first.click()
            return True
    except Exception:
        pass
    return False


def _click_first_account(page: Any, timeout: float) -> Flow[bool]:
    try:
        account = page.locator(_ACCOUNT_XPATH)
        yield account.wait_for(state="visible", timeout=timeout * 1000)
        yield account.click()
        return True
    except Exception:
        pass

    try:
        if (yield page.locator(IDENTIFIER_INPUT_SELECTOR).count()) > 0:
            return False
        items = page.locator("ul li")
        if (yield items.count()) > 0:
            yield items.first.click()
            return True
    except Exception:
        pass
    return False


def _fill_first(page: Any, selectors: Tuple[str, ...], text: str, timeout: float) -> Flow[bool]:
    for selector in selectors:
        try:
            field = page.locator(selector)
            yield field.wait_for(state="visible", timeout=timeout * 1000)
            yield field.fill(text)
            return True
        except Exception:
            pass
    return False


def _click_next_button(page: Any, timeout: float) -> Flow[bool]:
    for label in NEXT_LABELS:
        try:
            button = page.locator(f'button:has-text("{label}")')
            if (yield button.count()) > 0:
                yield button.first.click()
                return True
        except Exception:
            pass

    try:
        caption = page.locator(_NEXT_XPATH)
        yield caption.wait_for(state="visible", timeout=timeout * 1000)
        yield caption.locator("xpath=..").click()
        return True
    except Exception:
        pass

    try:
        button = page.locator('button div[role="button"]')
        if (yield button.count()) > 0:
            yield button.first.click()
            return True
    except Exception:
        pass
    return False


def sign_in(
    page: Any, password: str, step_timeout: float = 5.0, email: Optional[str] = None
) -> Flow[bool]:
    """
    Sign in to Google when the page shows a 'Sign in' link

    Args:
        page: Playwright page
        password: Google account password
        step_timeout: Timeout in seconds for each step
        email: Account email for the identifier page

    Returns:
        True if the user is signed in

    Raises:
        BrowserError: If a required step fails

    Example:
        >>> run_sync(sign_in(page, password, email="user@example.com"))
    """
    if not (yield from find_sign_in_button(page)):
        return True

    if not (yield from _click_sign_in_button(page)):
        raise BrowserError("Auto sign-in failed: Could not click 'Sign in' button")
    yield page.wait_for_timeout(1500)

    if not (yield from _click_first_account(page, step_timeout)):
        if not email:
            raise BrowserError(
                "Auto sign-in failed: Could not select account from the list "
                "(no account email configured for the identifier page)"
            )
        if not (yield from _fill_first(page, EMAIL_SELECTORS, email, step_timeout)):
            raise BrowserError("Auto sign-in failed: Could not select account from the list")
        yield page.wait_for_timeout(500)
        if not (yield from _click_next_button(page, step_timeout)):
            raise BrowserError("Auto sign-in failed: Could not click 'Next' after email")
    yield page.wait_for_timeout(1500)

    password_selectors = ('input[type="password"]', _PASSWORD_XPATH)
    if not (yield from _fill_first(page, password_selectors, password, step_timeout)):
        raise BrowserError("Auto sign-in failed: Could not find or fill password input")
    yield page.wait_for_timeout(500)

    if not (yield from _click_next_button(page, step_timeout)):
        raise BrowserError("Auto sign-in failed: Could not click 'Next' button after password")
    yield page.wait_for_timeout(1500)

    if (yield from find_sign_in_button(page)):
        raise BrowserError(
            "Auto sign-in failed: 'Sign in' button still present after login. "
            "The password may be incorrect or additional verification is required."
        )
    return True


def auto_google_sign_in(
    page: Any, password: str, step_timeout: float = 5.0, email: Optional[str] = None
) -> bool:
    """
    Automatically sign in to Google if a 'Sign in' button is detected.

    This function checks if the user is logged in by looking for the sign-in
    link on Google Trends. If found, it performs the full login flow:
    1. Click "Sign in" button
    2. Select the account — from the chooser, or by entering `email` when
       Google shows the identifier page instead (profile lost its remembered
       account, e.g. after a server-side session revocation)
    3. Enter password
    4. Click "Next"

    If no sign-in button is found, the user is already logged in and
    the function returns True immediately.

    Args:
        page: Playwright Page object (from Camoufox context).
        password: Google account password.
        step_timeout: Timeout in seconds for each step (default: 5.0).
        email: Account email for the identifier page fallback (optional but
               strongly recommended — without it a signed-out profile cannot
               recover).

    Returns:
        True if sign-in completed successfully or user was already signed in.

    Raises:
        BrowserError: If a required step fails (with descriptive message).

    Example:
        >>> auto_google_sign_in(page, password, email="user@example.com")
    """
    return run_sync(sign_in(page, password, step_timeout, email))


async def auto_google_sign_in_async(
    page: Any, password: str, step_timeout: float = 5.0, email: Optional[str] = None
) -> bool:
    """
    Async version of auto_google_sign_in.

    Args:
        page: Async Playwright Page object (from AsyncCamoufox context).
        password: Google account password.
        step_timeout: Timeout in seconds for each step (default: 5.0).
        email: Account email for the identifier page fallback.

    Returns:
        True if sign-in completed successfully or user was already signed in.

    Raises:
        BrowserError: If a required step fails (with descriptive message).

    Example:
        >>> await auto_google_sign_in_async(page, password, email="user@example.com")
    """
    return await run_async(sign_in(page, password, step_timeout, email))
