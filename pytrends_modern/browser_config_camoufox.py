"""Browser configuration for Camoufox automation"""

import os as os_module
import warnings
from typing import Any, Dict, Optional, Union


class BrowserConfig:
    """Configuration for Camoufox browser automation.

    Uses Camoufox (Playwright Firefox) with advanced fingerprinting and
    anti-detection to bypass Google's bot detection.

    ⚠️ LIMITATIONS:
    - Only 1 keyword supported (no comparison)
    - Persistent profiles need a one-time Google login. A temporary browser
      (persistent_context=False) needs no login.

    Args:
        headless: Run browser in headless mode (default: False)
                 - False: Show browser window (for local development)
                 - True: True headless mode, no display needed
                 - 'virtual': Use Xvfb virtual display (for Docker containers)
        proxy_server: Proxy server URL (e.g., 'http://proxy.com:8080')
        proxy_username: Proxy username (for authenticated proxies)
        proxy_password: Proxy password (for authenticated proxies)
        user_data_dir: Browser profile directory to persist login session.
                      Default: ~/.config/camoufox-pytrends-profile
        humanize: Enable human-like cursor movement (default: True)
        os: Operating system for fingerprint ('windows', 'macos', 'linux')
        geoip: Auto-detect geolocation from proxy IP (default: True if proxy)
        rotate_fingerprint: Deprecated, has no effect. Camoufox generates a new
                          fingerprint for every session.
        min_delay: Minimum delay between requests in seconds (default: 2)
        max_delay: Maximum delay between requests in seconds (default: 5)
        persistent_context: Keep browser profile between sessions (default: True)
                          Set to False to use fresh profile each time (helps avoid 429)
        timeframe: Time range used when build_payload() gets none (default: 'today 1-m')
        youtube: Search YouTube when build_payload() gets no gprop (default: False)
        google_sign_in: Automatically sign in to Google if not logged in (default: False)
                       When True, detects "Sign in" button and auto-completes login.
                       Password can be set via google_password or GOOGLE_ACC_PASSWORD env var.
        google_password: Google account password for auto sign-in.
                        Falls back to GOOGLE_ACC_PASSWORD environment variable if not set.
        google_email: Account email for auto sign-in. Only needed when the profile has
                     lost its remembered account and Google shows the email ("identifier")
                     page instead of the account chooser — without it that state is
                     unrecoverable.

    Example:
        >>> from pytrends_modern import TrendReq, BrowserConfig
        >>> config = BrowserConfig(headless=True, persistent_context=False)
        >>> pytrends = TrendReq(browser_config=config)
        >>> pytrends.kw_list = ['Python']
        >>> df = pytrends.interest_over_time()
        >>>
        >>> # With proxy
        >>> config = BrowserConfig(
        ...     proxy_server='http://proxy.com:8080',
        ...     proxy_username='user',
        ...     proxy_password='pass',
        ...     geoip=True
        ... )
    """

    # Firefox preferences that disable GPU/hardware acceleration.
    # Applied by default when running in Docker/CI environments without GPU.
    DOCKER_GPU_PREFS: Dict[str, Any] = {
        "gfx.webrender.software": True,
        "layers.acceleration.disabled": True,
        "layers.gpu-process.enabled": False,
        "gfx.canvas.accelerated": False,
    }

    def __init__(
        self,
        headless: Union[bool, str] = False,
        proxy_server: Optional[str] = None,
        proxy_username: Optional[str] = None,
        proxy_password: Optional[str] = None,
        user_data_dir: Optional[str] = None,
        humanize: bool = True,
        os: str = "linux",
        geoip: bool = True,
        rotate_fingerprint: bool = True,
        min_delay: float = 2.0,
        max_delay: float = 5.0,
        persistent_context: bool = True,
        custom_config: Optional[Dict[str, Any]] = None,
        timeframe: str = "today 1-m",
        youtube: bool = False,
        google_sign_in: bool = False,
        google_password: Optional[str] = None,
        google_email: Optional[str] = None,
        firefox_user_prefs: Optional[Dict[str, Any]] = None,
    ):
        self.headless = headless
        self.proxy_server = proxy_server
        self.proxy_username = proxy_username
        self.proxy_password = proxy_password
        self.user_data_dir = user_data_dir or os_module.path.expanduser(
            "~/.config/camoufox-pytrends-profile"
        )
        self.humanize = humanize
        self.os = os
        self.geoip = geoip if proxy_server else False
        if not rotate_fingerprint:
            warnings.warn("rotate_fingerprint has no effect", DeprecationWarning, stacklevel=2)
        self.rotate_fingerprint = rotate_fingerprint
        self.min_delay = min_delay
        self.max_delay = max_delay
        self.persistent_context = persistent_context
        self.custom_config = custom_config or {}
        self.timeframe = timeframe
        self.youtube = youtube
        self.google_sign_in = google_sign_in
        self.google_password = google_password
        self.google_email = google_email
        self.firefox_user_prefs = firefox_user_prefs
