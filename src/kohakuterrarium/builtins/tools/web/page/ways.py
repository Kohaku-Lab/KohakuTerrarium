"""The ways to read one page: plainly, in a browser of KT's own, by a reader service.

Each raises an exception when it does not work; ``HopRefused`` when the network
policy of the call refuses an address.
"""

import asyncio
import re
from dataclasses import dataclass
from ipaddress import ip_address
from typing import Any
from urllib.parse import urlsplit

from kohakuterrarium.builtins.tools.network import HOP_HOOKS, HopRefused, active_policy
from kohakuterrarium.builtins.tools.web.page.markdown import PageText, page_text
from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.errors import KTError
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.outside.clients import async_client

httpx = deferred_module("httpx")
browser_errors = deferred_module("kohakuterrarium.browser.errors")
browser_program = deferred_module("kohakuterrarium.browser.program.here")
read_page_for = deferred(
    "kohakuterrarium.builtins.plugins.browser.reading:read_page_for"
)

TIMEOUT_S = 30.0
USER_AGENT = "Mozilla/5.0 (compatible; KohakuTerrarium/1.0)"
READER = "https://r.jina.ai/"
READER_MIN_CHARS = 50
# Above the text of a page the reader says when the site answered with an error page.
_READER_HEAD = 2000
_READER_REFUSED = re.compile(r"^Warning: Target URL returned error ([45]\d\d)", re.M)
_PRIVATE_NAMES = (".local", ".localhost", ".internal", ".lan", ".home.arpa")
HTML_TYPES = ("", "text/html", "application/xhtml+xml")
TEXT_TYPES = ("application/json", "application/xml", "application/yaml")
TEXT_ENDINGS = ("+json", "+xml", "+yaml")


class NotReadError(KTError, RuntimeError):
    """This way did not give the text of the page."""


@dataclass(frozen=True)
class Answer:
    """What a server answered: its text, the kind of text, and from which address."""

    text: str
    kind: str
    url: str = ""
    data: bytes = b""

    @property
    def is_html(self) -> bool:
        return self.kind in HTML_TYPES

    @property
    def is_pdf(self) -> bool:
        return self.kind == "application/pdf" or self.data.startswith(b"%PDF-")

    @property
    def is_text(self) -> bool:
        return (
            self.is_html
            or self.kind.startswith("text/")
            or self.kind in TEXT_TYPES
            or self.kind.endswith(TEXT_ENDINGS)
        )


async def ask(url: str, context: Any = None) -> Answer:
    """The answer of the server itself, without a browser.

    For a creature that works on another computer that one asks.
    """
    response = await _get(url, hands=hands_of(context))
    kind = response.headers.get("content-type", "").split(";")[0].strip().lower()
    is_pdf = kind == "application/pdf" or response.content.startswith(b"%PDF-")
    text = "" if is_pdf else response.text
    return Answer(text, kind, str(response.url), response.content)


async def by_browser(url: str, context: Any) -> PageText:
    """The page as a browser shows it that is opened for this and has no logins."""
    if hands_of(context) is not None and is_private(url):
        raise NotReadError("the browser here does not reach the other computer")
    if not await asyncio.to_thread(browser_program.PROGRAM.uses):
        raise NotReadError("there is no browser here")
    try:
        page = await read_page_for(context, url)
    except browser_errors.NavigationBlockedError as exc:
        if active_policy() is not None:
            raise HopRefused(str(exc)) from None
        raise
    if page.status is not None and page.status >= 400:
        raise NotReadError(f"HTTP {page.status}")
    return page_text(page.html, page.text, page.url or url)


def is_private(url: str) -> bool:
    """Whether only this computer or its own network can reach the host of ``url``."""
    host = (urlsplit(url).hostname or "").rstrip(".")
    try:
        return not ip_address(host).is_global
    except ValueError:
        return "." not in host or host.endswith(_PRIVATE_NAMES)


async def by_reader(url: str) -> str:
    """Markdown of the Jina Reader service, where the policy allows to ask it."""
    if is_private(url):
        raise NotReadError("not asked, it cannot reach this address")
    try:
        response = await _get(READER + url, {"Accept": "text/markdown"})
    except HopRefused as exc:
        raise NotReadError(str(exc)) from None
    if len(response.text.strip()) < READER_MIN_CHARS:
        raise NotReadError("the reader service gave no text")
    if refused := _READER_REFUSED.search(response.text[:_READER_HEAD]):
        raise NotReadError(f"the reader service got HTTP {refused[1]}")
    return response.text


async def _get(
    url: str, headers: dict[str, str] | None = None, hands: Any = None
) -> Any:
    goes_out = {} if hands is None else {"transport": hands.transport()}
    async with async_client(
        **goes_out,
        timeout=TIMEOUT_S,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT, **(headers or {})},
        event_hooks=HOP_HOOKS,
    ) as client:
        response = await client.get(url)
        response.raise_for_status()
        return response


__all__ = ["Answer", "NotReadError", "ask", "by_browser", "by_reader"]
