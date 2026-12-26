import json
from unittest.mock import AsyncMock, MagicMock
from urllib.parse import parse_qs, urlsplit

WIDGETS = "https://trends.google.com/trends/api/widgetdata/"
RELATED = {"default": {"rankedList": [{"rankedKeyword": [{"query": "q", "value": 9}]}]}}
RESPONSES = {
    WIDGETS
    + "multiline?req=x": {
        "default": {"timelineData": [{"time": "1640995200", "value": [50], "isPartial": True}]}
    },
    WIDGETS
    + "comparedgeo?req=x": {
        "default": {"geoMapData": [{"geoCode": "US", "geoName": "United States", "value": [80]}]}
    },
    WIDGETS + "relatedsearches?req=%7B%22keywordType%22%3A%22QUERY%22%7D": RELATED,
    WIDGETS + "relatedsearches?req=%7B%22keywordType%22%3A%22ENTITY%22%7D": RELATED,
}


def query(url):
    return {name: values[0] for name, values in parse_qs(urlsplit(url).query).items()}


def sync_browser(responses=None):
    page, visited = MagicMock(), []

    def goto(url, **kwargs):
        visited.append(url)
        handler = page.on.call_args.args[1]
        for source, data in (RESPONSES if responses is None else responses).items():
            body = b")]}'\n" + json.dumps(data).encode()
            handler(MagicMock(url=source, body=lambda body=body: body))

    page.goto.side_effect = goto
    module = MagicMock()
    context = module.Camoufox.return_value.__enter__.return_value.new_context.return_value
    context.pages = [page]
    return module, page, visited


def async_browser(responses=None):
    page, visited = MagicMock(), []

    async def goto(url, **kwargs):
        visited.append(url)
        handler = page.on.call_args.args[1]
        for source, data in (RESPONSES if responses is None else responses).items():
            body = b")]}'\n" + json.dumps(data).encode()
            await handler(MagicMock(url=source, body=AsyncMock(return_value=body)))

    page.goto = goto
    page.wait_for_timeout = AsyncMock()
    module = MagicMock()
    context = MagicMock(pages=[page])
    browser = module.AsyncCamoufox.return_value.__aenter__.return_value
    browser.new_context = AsyncMock(return_value=context)
    return module, page, visited


class LoginPage:
    """Google sign-in without a remembered account: the identifier page appears"""

    def __init__(self, is_async=False, accepts_password=True):
        self.is_async = is_async
        self.accepts_password = accepts_password
        self.signed_in = False
        self.filled = {}

    def result(self, value=None):
        if not self.is_async:
            return value

        async def call():
            return value

        return call()

    def locator(self, selector):
        return LoginLocator(self, selector)

    def wait_for_timeout(self, ms):
        return self.result()

    def goto(self, url, **kwargs):
        return self.result()

    def on(self, event, handler):
        pass


class LoginLocator:
    def __init__(self, page, selector):
        self.page = page
        self.selector = selector
        self.first = self

    @property
    def exists(self):
        if "Sign in" in self.selector:
            return not self.page.signed_in
        return any(part in self.selector for part in ("#identifierId", "password", '"Next"'))

    def count(self):
        return self.page.result(int(self.exists))

    def is_visible(self):
        return self.page.result(self.exists)

    def text_content(self):
        return self.page.result("")

    def wait_for(self, **kwargs):
        if not self.exists:
            raise TimeoutError(self.selector)
        return self.page.result()

    def fill(self, text):
        self.page.filled["password" if "password" in self.selector else "email"] = text
        return self.page.result()

    def click(self):
        if '"Next"' in self.selector and "password" in self.page.filled:
            self.page.signed_in = self.page.accepts_password
        return self.page.result()
