"""The check of pages: a website somewhere else gets in only after it was paired.

It sits just inside CORS, so a refused page can read why. Without a pairing such a page
reaches the two pairing steps, ``/healthz`` and what ``kt-link`` calls, nothing else. Every
other caller passes, but for one whose browser says that a link or picture of a website names
a network folder.
"""

from starlette.datastructures import Headers
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth.gates.entrance_mark import device_of
from kohakuterrarium.api.auth.gates.link_paths import LINK_PATHS
from kohakuterrarium.api.auth.gates.page_mark import PAGE_SCOPE_KEY, PairedPage
from kohakuterrarium.api.auth.gates.public_requests import host_name, refusal
from kohakuterrarium.api.remote_access.pages.pages import ForeignPages
from kohakuterrarium.api.remote_access.pages.rule import (
    NAMELESS,
    foreign_page,
    page_after_share,
)
from kohakuterrarium.api.remote_access.pages.tailnet import TailnetNames
from kohakuterrarium.api.remote_access.pairing.agent import device_name
from kohakuterrarium.api.remote_access.pairing.body import read_small_json
from kohakuterrarium.api.remote_access.pairing.devices import note_use
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

START_PATH = "/api/remote-access/pages/start"
WAIT_PATH = "/api/remote-access/pages/wait"
_OPEN_PATHS = frozenset({"/healthz", *LINK_PATHS})
REFUSED = "page_not_allowed"
_OTHER_WAYS = (
    "Setting a host token or accounts there works too, and so does 'I protect it "
    "myself' under Settings > Phone and remote."
)
_UNKNOWN = (
    "This KohakuTerrarium does not know the website {page}: on its computer, open "
    "Settings > Phone and remote, press 'Show a code' at 'Allow another page', and "
    "enter that code on this page. " + _OTHER_WAYS
)
_NAMELESS = (
    "This KohakuTerrarium does not answer a page without an address of its own, such "
    "as a file opened in the browser: open it from a web address. " + _OTHER_WAYS
)
_SHARE = "This KohakuTerrarium opens no network folder for a link or picture elsewhere."


class PageGateMiddleware:
    """Refuse the pages of other websites that nobody has allowed."""

    def __init__(self, app: ASGIApp, pages: ForeignPages) -> None:
        self._app = app
        self._pages = pages
        self._tailnet = TailnetNames()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and (sender := page_after_share(scope)) is not None:
            logger.warning("A website asked for a network folder", website=sender)
            await refusal(scope, REFUSED, _SHARE)(scope, receive, send)
            return
        website = self._website(scope)
        if website is None or await self._tailnet.has(
            host_name(website.partition("//")[2])
        ):
            await self._app(scope, receive, send)
            return
        page = self._pages.find(scope, website)
        if page is None:
            answer = await self._answer_stranger(website, scope, receive)
            await answer(scope, receive, send)
            return
        if self._pages.devices.needs_touch(page):
            note_use(self._pages.devices, page)
        scope[PAGE_SCOPE_KEY] = PairedPage(page.id, page.name, website)
        await self._pages.connections.run(page.id, self._app, scope, receive, send)

    def _website(self, scope: Scope) -> str | None:
        """The website that has to be known for this request; None when none has."""
        if (
            scope["type"] not in ("http", "websocket")
            or not self._pages.checked
            or device_of(scope) is not None
            or scope["path"] in _OPEN_PATHS
        ):
            return None
        return foreign_page(scope)

    async def _answer_stranger(
        self, website: str, scope: Scope, receive: Receive
    ) -> Response:
        steps = {START_PATH: self._start, WAIT_PATH: self._wait}
        step = steps.get(scope["path"])
        if (
            step is not None
            and website != NAMELESS
            and scope["type"] == "http"
            and scope["method"] == "POST"
        ):
            request = Request(scope, receive)
            answer = await step(website, request)
            answer.headers["Cache-Control"] = "no-store"
            return answer
        self._pages.note_refused(website)
        text = _NAMELESS if website == NAMELESS else _UNKNOWN.format(page=website)
        return refusal(scope, REFUSED, text)

    async def _start(self, website: str, request: Request) -> Response:
        code = str((await read_small_json(request)).get("code", ""))
        agent = device_name(Headers(scope=request.scope).get("user-agent", ""))
        waiting = self._pages.desk.claim(code, agent, website)
        if waiting is None:
            return JSONResponse({"error": "code_not_valid"}, 401)
        return JSONResponse({"ticket": waiting.ticket, "number": waiting.number})

    async def _wait(self, website: str, request: Request) -> Response:
        ticket = str((await read_small_json(request)).get("ticket", ""))
        waiting = self._pages.desk.look(ticket, website)
        if waiting is None:
            return JSONResponse({"state": "gone"}, 401)
        answer = {"state": waiting.answer}
        if waiting.answer == "allowed":
            answer["key"] = await run_in_io_executor(
                self._pages.allow, waiting.device, website
            )
            logger.info("Page allowed", website=website)
        return JSONResponse(answer)


__all__ = ["REFUSED", "START_PATH", "WAIT_PATH", "PageGateMiddleware"]
