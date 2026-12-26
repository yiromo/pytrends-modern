"""
HTTP transport for Google Trends: cookies, retries and proxy rotation
"""

import logging
import random
import time
from typing import Any, Dict, List, Optional, Tuple, Union

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from pytrends_modern import exceptions
from pytrends_modern.config import BASE_TRENDS_URL, ERROR_CODES, USER_AGENTS

logger = logging.getLogger(__name__)


class HttpClient:
    """requests-based transport used outside browser mode"""

    GET_METHOD = "get"
    POST_METHOD = "post"

    def _configure_http(
        self,
        hl: str,
        timeout: Tuple[int, int],
        proxies: Optional[Union[List[str], Dict[str, str]]],
        retries: int,
        backoff_factor: float,
        requests_args: Optional[Dict[str, Any]],
        rotate_user_agent: bool,
    ) -> None:
        self.hl = hl
        self.timeout = timeout
        self.retries = retries
        self.backoff_factor = backoff_factor
        self.rotate_user_agent = rotate_user_agent
        self.requests_args: Dict[str, Any] = dict(requests_args or {})
        self.cookies: Dict[str, str] = {}

        # Handle proxies
        self.proxies: List[str] = []
        self.proxy_index = 0
        if isinstance(proxies, dict):
            # Store dict format in requests_args
            self.requests_args["proxies"] = proxies
        elif proxies:
            self.proxies = list(proxies)

        # Setup headers
        self.headers: Dict[str, str] = {
            "accept-language": hl,
            "User-Agent": self._get_user_agent(),
            **self.requests_args.pop("headers", {}),
        }

    def _get_user_agent(self) -> str:
        """Get a random user agent"""
        return random.choice(USER_AGENTS) if self.rotate_user_agent else USER_AGENTS[0]

    def _get_google_cookie(self) -> Dict[str, str]:
        """
        Get Google NID cookie for requests

        Returns:
            Dictionary containing NID cookie

        Raises:
            exceptions.ResponseError: If unable to get cookie
        """
        max_attempts = 3
        for attempt in range(1, max_attempts + 1):
            kwargs = {"timeout": self.timeout, **self.requests_args}
            if self.proxies:
                kwargs["proxies"] = {"https": self.proxies[self.proxy_index]}
            try:
                response = requests.get(
                    f"{BASE_TRENDS_URL}/?geo={self.hl[-2:]}", headers=self.headers, **kwargs
                )
                cookies = {
                    name: value
                    for name, value in response.cookies.items()
                    if name == "NID" and value
                }
                if cookies:
                    return cookies
            except requests.exceptions.ProxyError as e:
                if len(self.proxies) < 2:
                    raise exceptions.ResponseError("No working proxies available") from e
                logger.warning("Proxy %s failed, trying the next one", self.proxy_index)
                self.proxies.pop(self.proxy_index)
                self.proxy_index %= len(self.proxies)
            except Exception as e:
                logger.warning("Could not get cookie (attempt %s/%s): %s", attempt, max_attempts, e)
            if attempt < max_attempts:
                time.sleep(attempt)

        # Return empty dict if all attempts fail (some endpoints work without cookies)
        logger.warning("Could not get Google cookie, proceeding without it")
        return {}

    def _get_new_proxy(self) -> None:
        """Rotate to next proxy in list"""
        if self.proxies:
            self.proxy_index = (self.proxy_index + 1) % len(self.proxies)

    def _session(self) -> requests.Session:
        session = requests.Session()
        # Setup retries if configured
        if self.retries > 0 or self.backoff_factor > 0:
            retry_strategy = Retry(
                total=self.retries,
                read=self.retries,
                connect=self.retries,
                backoff_factor=self.backoff_factor,
                status_forcelist=ERROR_CODES,
                raise_on_status=False,
                allowed_methods=frozenset(["GET", "POST"]),
            )
            adapter = HTTPAdapter(max_retries=retry_strategy)
            session.mount("https://", adapter)
            session.mount("http://", adapter)
        session.headers.update(self.headers)
        return session

    def _request(self, url: str, method: str = GET_METHOD, **kwargs: Any) -> requests.Response:
        """
        Send one request and move on to the next proxy whatever the outcome

        Args:
            url: Target URL
            method: HTTP method ('get' or 'post')
            **kwargs: Additional arguments for requests

        Returns:
            Successful response

        Raises:
            exceptions.TooManyRequestsError: If rate limited (HTTP 429)
            exceptions.ResponseError: For other HTTP errors
        """
        session = self._session()
        if self.proxies:
            self.cookies = self._get_google_cookie()
            session.proxies.update({"https": self.proxies[self.proxy_index]})

        request_kwargs: Dict[str, Any] = {
            "timeout": self.timeout,
            "cookies": self.cookies,
            **self.requests_args,
            **kwargs,
        }
        send = session.post if method == self.POST_METHOD else session.get
        try:
            response = send(url, **request_kwargs)
        except requests.exceptions.RequestException as e:
            raise exceptions.ResponseError(f"Request failed: {str(e)}") from e
        finally:
            self._get_new_proxy()

        if response.status_code == 429:
            raise exceptions.TooManyRequestsError.from_response(response)
        if response.status_code != 200:
            raise exceptions.ResponseError.from_response(response)
        return response
