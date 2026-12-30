"""Requests to the KT this session belongs to: the server it runs in, else the one of this
computer, which is started when something is asked of it."""

import asyncio
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from kohakuterrarium.terminal.ktui.asked.elsewhere import Next
from kohakuterrarium.terminal.ktui.format import reason_line
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.remote.resuming import resumed
from kohakuterrarium.terminal.ktui.remote.servers import client_of, refusal
from kohakuterrarium.terminal.ktui.words import said_by_server, say
from kohakuterrarium.studio.gems.words import refused
from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.page_links import page_address
from kohakuterrarium.utils.network.on_demand import ensure_server

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

httpx = deferred_module("httpx")
sign_in = deferred("kohakuterrarium.terminal.ktui.remote.server_login:sign_in")
load_operations = deferred("kohakuterrarium.studio.node.operations:load")

logger = get_logger(__name__)

SECONDS = 60
START_SECONDS = 120
# How long a reason stays that takes a while to read.
REASON_SECONDS = 10


def named(name: str) -> str:
    """A name or an id as one part of a path."""
    return quote(name, safe="")


class Kt:
    """``KtuiShell.kt``."""

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        # the server of this computer, once it was needed
        self._url = ""

    @property
    def session(self) -> Any:
        """The attached session; None when it runs in ktui itself."""
        engine = self.shell.engine
        return engine.session if getattr(engine, "keeps_running", False) else None

    async def url(self) -> str:
        """The address of its server, which runs then."""
        if self.session is not None:
            return self.session.base_url
        if not self._url:
            waits = asyncio.get_running_loop().call_later(
                1.0, self.shell.app.notify, say("KT starts in the background…"), "info"
            )
            try:
                url = (await asyncio.to_thread(ensure_server))["url"]
                if why := await sign_in(url, self.shell.app):
                    raise RemoteError(why)
            except RuntimeError as exc:
                raise RemoteError(refused(str(exc))) from exc
            finally:
                waits.cancel()
            self._url = url
        return self._url

    async def get(self, path: str, **params: Any) -> Any:
        if params:
            path = f"{path}?{httpx.QueryParams(params)}"
        return await self._ask("GET", path)

    async def post(self, path: str, body: Any = None, seconds: float = SECONDS) -> Any:
        return await self._ask("POST", path, body or {}, seconds)

    async def patch(self, path: str, body: Any) -> Any:
        return await self._ask("PATCH", path, body)

    async def put(self, path: str, body: Any) -> Any:
        return await self._ask("PUT", path, body)

    async def delete(self, path: str, seconds: float = SECONDS) -> Any:
        return await self._ask("DELETE", path, seconds=seconds)

    async def content(self, path: str) -> bytes:
        """A file."""
        return (await self._request("GET", path, None, SECONDS)).content

    async def _ask(
        self, method: str, path: str, body: Any = None, seconds: float = SECONDS
    ) -> Any:
        response = await self._request(method, path, body, seconds)
        return response.json() if response.content else None

    async def _request(
        self, method: str, path: str, body: Any, seconds: float
    ) -> "httpx.Response":
        if self.session is not None:
            return await self.session.request(method, path, body, seconds)
        try:
            async with client_of(await self.url()) as http:
                response = await http.request(method, path, json=body, timeout=seconds)
        except httpx.HTTPError as exc:
            # it may have stopped by itself: the next request starts it again
            self._url = ""
            why = str(exc) or type(exc).__name__
            raise RemoteError(say("server not reachable: {why}", why=why)) from exc
        if response.is_error:
            raise RemoteError(
                said_by_server(refusal(response)),
                response.status_code,
                problem_of(response),
            )
        return response

    # -- going elsewhere --------------------------------------------------

    async def attach(self, session_id: str, creature: str = "") -> None:
        """Leaves this session, which is saved, for one that runs in the server."""
        shell = self.shell
        if self.session is not None and self.session.session_id == session_id:
            self._is_here()
            return
        if self.session is not None:
            shell.leave_for(Next(session_id, creature))
            return
        shell.next_there = (await self.url(), session_id, creature)
        shell.exit()

    async def open_saved(self, name: str) -> None:
        """Goes to a session by the name it is saved under; the server resumes it when it
        does not run."""
        if self.held(name) is not None:
            self._is_here()
            return
        at = f"/api/sessions/{named(name)}/resume"
        post = partial(self.post, seconds=START_SECONDS)
        made = await resumed(post, at, self.shell.app.notify)
        await self.attach(made.get("session", made)["session_id"])

    def engine(self) -> LocalTerrariumService:
        """The engine of ktui itself, with what Studio can ask of it."""
        load_operations()
        return LocalTerrariumService(self.shell.engine)

    def held(self, name: str) -> Path | None:
        """The file of the session saved under ``name``, when ktui itself runs it: the server
        reads it, and only ktui writes it."""
        if self.session is not None:
            return None
        store = getattr(self.shell.focused.agent, "session_store", None)
        path = getattr(store, "path", None)
        if not path or normalize_session_stem(Path(path)) != name:
            return None
        return Path(path)

    def _is_here(self) -> None:
        self.shell.chrome.to_chat()
        self.shell.app.notify(say("This is that session."), "info")

    async def open_page(self, place: str) -> None:
        """Opens a place of the web page in the browser, or tells why it cannot."""
        shell = self.shell
        try:
            address = await self.url() + page_address(place)
        except RemoteError as exc:
            self.refused(exc)
            return
        shell.app.open_url(address)
        shell.app.notify(say("opened in the browser: {url}", url=address), "info")

    def refused(self, error: RemoteError, said: str = "{why}") -> None:
        """Tells why something did not work."""
        logger.debug("the KT refused", error=str(error))
        why = reason_line(refused(error.detail))
        self.shell.app.notify(say(said, why=why), "error", ttl=REASON_SECONDS)


def problem_of(response: "httpx.Response") -> dict[str, Any] | None:
    """What a chat app refused, as the server tells it apart: ``key``, ``text``, ``values``;
    or why a place is not reached: ``code``, ``message``, ``do``."""
    try:
        said = response.json()
        return said.get("problem") or said.get("reason")
    except (AttributeError, ValueError):
        return None


__all__ = ["Kt", "named", "problem_of"]
