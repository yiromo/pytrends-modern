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


def bodies(responses, url):
    if callable(responses):
        responses = responses(url)
    for source, data in (RESPONSES if responses is None else responses).items():
        yield source, b")]}'\n" + json.dumps(data).encode()


def sync_browser(responses=None, visited=None):
    page, visited = MagicMock(), [] if visited is None else visited

    def goto(url, **kwargs):
        visited.append(url)
        handler = page.on.call_args.args[1]
        for source, body in bodies(responses, url):
            handler(MagicMock(url=source, body=lambda body=body: body))

    page.goto.side_effect = goto
    module = MagicMock()
    context = module.Camoufox.return_value.__enter__.return_value.new_context.return_value
    context.pages = [page]
    return module, page, visited


def async_browser(responses=None, visited=None):
    page, visited = MagicMock(), [] if visited is None else visited

    async def goto(url, **kwargs):
        visited.append(url)
        handler = page.on.call_args.args[1]
        for source, body in bodies(responses, url):
            await handler(MagicMock(url=source, body=AsyncMock(return_value=body)))

    page.goto = goto
    page.wait_for_timeout = AsyncMock()
    module = MagicMock()
    context = MagicMock(pages=[page])
    browser = module.AsyncCamoufox.return_value.__aenter__.return_value
    browser.new_context = AsyncMock(return_value=context)
    return module, page, visited


class LoginPage:
    """Google sign-in as a state machine: only the elements of the current step exist"""

    def __init__(self, is_async=False, remembered=False, accepts_password=True):
        self.is_async = is_async
        self.remembered = remembered
        self.accepts_password = accepts_password
        self.signed_in = False
        self.step = "trends"
        self.filled = {}
        self.visited = []
        self.handler = None

    def result(self, value=None, error=None):
        if not self.is_async:
            if error:
                raise error
            return value

        async def call():
            if error:
                raise error
            return value

        return call()

    def visible(self, selector):
        return {
            "trends": not self.signed_in and 'aria-label="Sign in"' in selector,
            "chooser": selector.endswith("/ul/li[1]"),
            "identifier": "#identifierId" in selector or '"Next"' in selector,
            "password": 'type="password"' in selector or '"Next"' in selector,
        }[self.step]

    def click(self, selector):
        if self.step == "trends":
            self.step = "chooser" if self.remembered else "identifier"
        elif self.step == "chooser" or (self.step == "identifier" and "identifier" in self.filled):
            self.step = "password"
        elif self.step == "password" and "password" in self.filled:
            self.step, self.signed_in = "trends", self.accepts_password

    def locator(self, selector):
        return LoginLocator(self, selector)

    def wait_for_timeout(self, ms):
        return self.result()

    def on(self, event, handler):
        self.handler = handler

    def goto(self, url, **kwargs):
        self.visited.append(url)
        self.step = "trends"
        replies = list(bodies(None, url)) if self.signed_in else []
        if not self.is_async:
            for source, body in replies:
                self.handler(MagicMock(url=source, body=lambda body=body: body))
            return None

        async def load():
            for source, body in replies:
                await self.handler(MagicMock(url=source, body=AsyncMock(return_value=body)))

        return load()


class LoginLocator:
    def __init__(self, page, selector):
        self.page = page
        self.selector = selector
        self.first = self

    def act(self, action):
        if not self.page.visible(self.selector):
            return self.page.result(error=TimeoutError(self.selector))
        action()
        return self.page.result()

    def count(self):
        return self.page.result(int(self.page.visible(self.selector)))

    def is_visible(self):
        return self.page.result(self.page.visible(self.selector))

    def text_content(self):
        return self.page.result("")

    def wait_for(self, **kwargs):
        return self.act(lambda: None)

    def fill(self, text):
        return self.act(lambda: self.page.filled.update({self.page.step: text}))

    def click(self):
        return self.act(lambda: self.page.click(self.selector))
