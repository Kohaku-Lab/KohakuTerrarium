"""ktui as a client of a KT server (``kt serve`` / ``kt web``): one session that runs there,
driven like a local one.

:class:`RemoteSession` reads the session's creatures and channels over REST, opens the chat
socket (``/ws/sessions/{sid}/creatures/{cid}/chat``, which carries every creature of the
graph) and turns its frames into the calls a creature's output makes, so ktui's own output
module draws them. Messages, replies to questions and approvals go back as socket frames;
interrupt, stop, background, model and folder switches and commands as REST calls (the
stand-ins in ``remote_proxies.py``).

A connection that dropped, or whose server says nothing for some time, is made again with a
growing pause; once back, every transcript is drawn again from the server's history and live
frames go on (running jobs come back with it). What the user said meanwhile is kept and goes
out then, once (``remote_outbox.py``); ``remote_line.py`` says what ktui waits for.
"""

import asyncio
import contextlib
import base64
import json
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable
from functools import partial
from pathlib import Path
from typing import Any, TypeVar

import httpx
from websockets.asyncio.client import connect as ws_connect
from websockets.exceptions import ConnectionClosed, InvalidHandshake, InvalidStatus

from kohakuterrarium.session.history.page_paths import whole_paths
from kohakuterrarium.session.machines.holder import HOST_NODE
from kohakuterrarium.studio.attach.bridge import NODE_LOST
from kohakuterrarium.studio.attach.io import TEAM_CHANGED
from kohakuterrarium.terminal.ktui.remote.absence import (
    Absence,
    absence_of,
    session_away,
)
from kohakuterrarium.terminal.ktui.remote.app_pass import AppPass
from kohakuterrarium.terminal.ktui.remote.errors import (
    LineLost,
    NotRunning,
    RemoteError,
    Unanswered,
)
from kohakuterrarium.terminal.ktui.remote.frames import (
    FrameDispatch,
    with_its_machine,
)
from kohakuterrarium.terminal.ktui.remote.line import (
    ASK_AFTER,
    GIVE_UP_AFTER,
    TRY_SECONDS,
    Line,
)
from kohakuterrarium.terminal.ktui.remote.news import follow_news
from kohakuterrarium.terminal.ktui.remote.own_node import OwnNode
from kohakuterrarium.terminal.ktui.remote.outbox import (
    PIECE,
    Letter,
    in_pieces,
)
from kohakuterrarium.terminal.ktui.remote.proxies import (
    RemoteCreature,
    RemoteEngine,
    in_turn,
)
from kohakuterrarium.terminal.ktui.remote.servers import way_in
from kohakuterrarium.terminal.ktui.splits import Moved
from kohakuterrarium.terminal.ktui.words import said_by_server, say
from kohakuterrarium.terrarium.events import EngineEvent, EventKind
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.network.address import named
from kohakuterrarium.utils.outside.clients import async_client
from kohakuterrarium.utils.outside.sockets import to_socket

logger = get_logger(__name__)

HISTORY_LIMIT = 400
# a picture larger than this stays a link
MEDIA_MAX_BYTES = 8 * 1024 * 1024
RETRY_PAUSES = (1.0, 2.0, 4.0, 5.0)
POLL_SECONDS = 5.0
SELDOM_SECONDS = 60.0
# so long the terminal waits for what the creatures have set before it opens
OPEN_SECONDS = 4.0
# what a server says when it has nothing to say
_BARE = ("Not Found", "Method Not Allowed", "Internal Server Error")
# a file goes to the server in pieces of so many bytes
UPLOAD_PIECE = 64 * 1024

T = TypeVar("T")


async def _nothing() -> None:
    pass


class RemoteSession(FrameDispatch):
    def __init__(self, base_url: str, session_id: str, token: str | None = None):
        super().__init__()
        self.base_url = base_url.rstrip("/")
        self.session_id = session_id
        # the ids of the session and of its parts on other machines
        self.ids = {session_id}
        self._way = way_in(self.base_url, token)
        self._app = AppPass(self.base_url)
        self.http = self._client()
        # clients of connections that went silent; what they still wait for ends by itself
        self._old_clients: list[httpx.AsyncClient] = []
        self.engine = RemoteEngine(self)
        self.creatures: dict[str, RemoteCreature] = {}
        self.channels: list[dict] = []
        # how the user arranged both in the lists of the session
        self.order: dict[str, list[str]] = {}
        self.channel_history: dict[str, list[dict]] = {}
        # creatures that were here and go on in another session of the server, by id
        self.moved: dict[str, Moved] = {}
        self.connected = False
        self.node = OwnNode(self)
        self.line = Line(
            self.outbox, self.node, lambda level, text: self.on_link(level, text)
        )
        # set while there is no connection, for calls that wait for a whole turn
        self._gone = asyncio.Event()
        # set when one is tried again, and then replaced
        self._again = asyncio.Event()
        # one post to a channel after the other
        self.posting = asyncio.Lock()
        self._closing = asyncio.Event()
        self._seen_messages: set[str] = set()
        # texts typed for questions, until the server has taken them
        self.typed_answers: dict[str, str] = {}
        # pictures fetched from the server, by URL
        self._media: dict[str, str] = {}
        self._subscribers: list[tuple[Any, asyncio.Queue]] = []
        self._tasks: set[asyncio.Task] = set()
        self._closed = False
        self._ws: Any = None
        # a drop asked for (channels, a part on another machine): no "connection lost" for it
        self._rejoining = False
        self._refreshing = asyncio.Lock()
        self._rejoin_wanted = False
        # whether the server says when the session changed, and when it was looked at last
        self.hears = False
        # The lists of what waits for the user that the server has news of.
        self.asked: set[str] = set()
        self.asked_news = asyncio.Event()
        self._looked_at = 0.0
        # whether who is here, or how it is called, is other than was told last: a reading
        # that is given up half-way leaves it to the next one
        self._moved = self._changed = False
        # creatures whose commands and settings are not known yet, and those asked now
        self._unread: set[str] = set()
        self._reading: set[str] = set()
        # creatures whose conversation could not be read, and is still to be drawn
        self.undrawn: set[str] = set()
        # whether the server runs the session
        self.running = True
        # set by the launcher: told about errors; told the state of the line (no text: fine);
        # draws the conversations before the first frame of a connection
        self.on_state: Callable[[str, str], None] = lambda level, text: None
        self.on_link: Callable[[str, str], None] = lambda level, text: None
        self.on_connect: Callable[[], Any] | None = None
        # told the id of a message that the server did not take
        self.on_refused: Callable[[str], Any] = lambda pending_id: None
        # called when somebody may have given the user a copy of something
        self.on_given: Callable[[], Awaitable[None]] = _nothing

    def _client(self) -> httpx.AsyncClient:
        return async_client(
            base_url=self.base_url,
            headers=self._way.headers,
            timeout=30,
            auth=self._app,
        )

    # -- REST -----------------------------------------------------------

    async def _call(
        self,
        method: str,
        path: str,
        body: Any = None,
        timeout: Any = 30,
        params: dict[str, str] | None = None,
    ) -> Any:
        if timeout is None:
            asked = self.request(method, path, body, timeout, params)
            response = await self._while_connected(asked)
        elif method == "GET":
            response = await self._asked_anew(
                partial(self.request, method, path, body, timeout, params)
            )
        else:
            with self.line.doing():
                response = await self.request(method, path, body, timeout, params)
        try:
            return response.json()
        except ValueError:
            return None

    async def _while_connected(self, call: Awaitable[T]) -> T:
        """The answer of a call that takes a whole turn; it is not waited for once the
        connection it came over is gone."""
        asked = asyncio.ensure_future(call)
        if await _comes_before(asked, self._gone):
            return asked.result()
        raise LineLost()

    async def _asked_anew(self, call: Callable[[], Awaitable[T]]) -> T:
        """What ``call`` reads; it is asked anew whenever a lost connection is tried again,
        since an answer of before may never come."""
        while True:
            again, asked = self._again, asyncio.ensure_future(call())
            if await _comes_before(asked, again):
                return asked.result()

    async def surely(self, call: Callable[[], Awaitable[T]]) -> T:
        """What ``call`` returns; it is made again until the server answered it."""
        while True:
            try:
                return await call()
            except RemoteError as exc:
                if exc.status is not None or self._closed:
                    raise
                logger.debug("asked again", error=str(exc))
            await asyncio.sleep(RETRY_PAUSES[0])

    async def reached(self) -> bool:
        """Whether the server answers now."""
        try:
            await self.request("GET", "/healthz", timeout=TRY_SECONDS / 2)
        except RemoteError as exc:
            return exc.status is not None
        return True

    async def post_surely(self, path: str, body: dict, text: str) -> Any:
        """Posts what the user typed, ``text``, as often as it takes: the server knows one
        that comes again by the id in ``body``."""
        with self.outbox.beside(text):
            return await self.surely(partial(self.post, path, body, TRY_SECONDS))

    async def upload(self, creature_id: str, path: Path) -> str:
        """Puts a file of this computer into the creature's folder; where it is there."""
        size = path.stat().st_size
        query = {
            "path": path.name,
            "session": self.session_id,
            "creature": creature_id,
        }

        async def pieces() -> AsyncIterator[bytes]:
            with path.open("rb") as file:
                while piece := await asyncio.to_thread(file.read, UPLOAD_PIECE):
                    yield piece
                    transfer.came(file.tell())
                    self.line.heard()

        with self.line.sending(size) as transfer:
            headers = {
                "Content-Type": "application/octet-stream",
                "Content-Length": str(size),
            }
            response = await self.request(
                "POST",
                "/api/files/upload",
                timeout=60,
                params=query,
                content=pieces(),
                headers=headers,
            )
        return str(response.json()["path"])

    async def request(
        self,
        method: str,
        path: str,
        body: Any = None,
        timeout: Any = 30,
        params: dict[str, str] | None = None,
        **sent: Any,
    ) -> httpx.Response:
        try:
            response = await self.http.request(
                method, path, json=body, timeout=timeout, params=params, **sent
            )
        except httpx.HTTPError as exc:
            late = isinstance(exc, httpx.TimeoutException)
            why = say("no answer in time") if late else str(exc) or type(exc).__name__
            raise RemoteError(say("server not reachable: {why}", why=why)) from exc
        self.line.heard()
        if response.status_code >= 400:
            status = response.status_code
            try:
                said = response.json()
                detail = said.get("detail")
            except Exception:
                said = {}
                detail = "" if "<" in response.text else response.text
            if isinstance(detail, dict):
                detail = detail.get("message") or detail
            if not detail or detail in _BARE:
                told = say("the server answered {code}", code=status)
            else:
                told = said_by_server(str(detail))
            unanswered = said.get("code") and said.get("machine")
            if unanswered:
                raise Unanswered(told, status)
            raise RemoteError(told, status, said.get("problem") or said.get("reason"))
        return response

    async def get(self, path: str, *, timeout: Any = 30, **params: Any) -> Any:
        if params:
            path = f"{path}?{httpx.QueryParams(params)}"
        return await self._call("GET", path, timeout=timeout)

    async def export(self, agent: str, fmt: str) -> str:
        """The full recorded conversation of one creature, as the server's viewer saves it."""
        query = httpx.QueryParams({"format": fmt, "agent": agent})
        path = f"/api/sessions/{named(self.session_id)}/export?{query}"
        return (await self.request("GET", path, timeout=120)).text

    async def viewed(self, view: str, **params: Any) -> dict[str, Any]:
        """A view of the record of this session, as the server's viewer reads it."""
        return await self.get(
            f"/api/sessions/{named(self.session_id)}/{view}", **params
        )

    async def opened(self) -> dict[str, Any]:
        """What the server's list of open sessions says of this one."""
        rows = await self.get("/api/sessions/open") or []
        return next((r for r in rows if r.get("runtime_id") in self.ids), {})

    async def title(self) -> str:
        """The name the session was given; empty when it has none."""
        return str((await self.opened()).get("title") or "")

    async def rename(self, title: str) -> None:
        """Gives the session its name, however long the server is away."""
        path = f"/api/sessions/{named(self.session_id)}/title"
        give = partial(self.request, "PUT", path, {"title": title}, TRY_SECONDS)
        with self.outbox.beside(title):
            await self.surely(give)

    async def post(
        self,
        path: str,
        body: Any = None,
        timeout: Any = 30,
        params: dict[str, str] | None = None,
    ) -> Any:
        """``timeout=None`` for calls that last a whole turn (a re-run)."""
        body = body if body is not None else {}
        return await self._call("POST", path, body, timeout, params)

    async def put(self, path: str, body: Any = None) -> Any:
        return await self._call("PUT", path, body)

    async def patch(self, path: str, body: Any = None) -> Any:
        return await self._call("PATCH", path, body)

    async def delete(self, path: str, body: Any = None) -> Any:
        return await self._call("DELETE", path, body)

    def spawn(self, coro: Any) -> asyncio.Task:
        task = asyncio.get_running_loop().create_task(self._quiet(coro))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def _quiet(self, coro: Any) -> Any:
        try:
            return await coro
        except Exception as exc:
            self.on_state("error", str(exc))
            return None

    async def _while_the_line_holds(self, coro: Any) -> None:
        """For what ktui asks by itself: that the server is not reached is said once, by
        the line."""
        try:
            await coro
        except RemoteError as exc:
            if exc.status is not None:
                self.on_state("error", str(exc))

    # -- the session ----------------------------------------------------

    async def open(self) -> None:
        """Reads the session (creatures, channels and their history, commands)."""
        await self.refresh_creatures(announce=False)
        if not self.creatures:
            raise RemoteError(
                say("session {session_id} has no creatures", session_id=self.session_id)
            )
        reads = asyncio.ensure_future(asyncio.gather(*map(self._read, self._present())))
        try:
            await asyncio.wait_for(asyncio.shield(reads), OPEN_SECONDS)
        except asyncio.TimeoutError:
            # its creatures may be held up, which is said once it is open
            self.spawn(self._later(reads))

    def home_of(self, creature_id: str) -> str:
        """The machine of a creature; empty when it is the server's own."""
        creature = self.creatures.get(creature_id)
        home = creature.home if creature is not None else HOST_NODE
        return "" if home == HOST_NODE else home

    def _present(self) -> list[RemoteCreature]:
        """The creatures whose machine is there."""
        return [c for c in self.creatures.values() if absence_of(c) is None]

    async def _later(self, reading: Awaitable[Any]) -> None:
        """A reading of creatures that is made again when the server had no answer."""
        try:
            await reading
        except RemoteError as exc:
            if exc.status is not None and exc.status < 500:
                self.on_state("error", str(exc))

    async def _read(self, creature: RemoteCreature) -> None:
        """Reads what it knows and has set, unless that is under way."""
        cid, agent = creature.creature_id, creature.agent
        if cid in self._reading:
            return
        self._reading.add(cid)
        self._unread.add(cid)
        try:
            await asyncio.gather(agent.load_commands(), agent.load_state())
            self._unread.discard(cid)
        except RemoteError as exc:
            if exc.status is not None and exc.status < 500:
                self._unread.discard(cid)
            raise
        finally:
            self._reading.discard(cid)

    async def _members(self) -> list[dict]:
        """The creatures of the session; of the one it is part of once a merge ended it."""
        listed = await self._listed()
        parts = {str(info["graph_id"]) for info in listed if info.get("graph_id")}
        self.ids = {self.session_id, *parts}
        return listed

    async def _listed(self) -> list[dict]:
        path = "/api/sessions/active"
        try:
            return await self.get(f"{path}/{named(self.session_id)}/creatures") or []
        except RemoteError as exc:
            if exc.status != 404:
                raise
            there = await self._merged_into(path)
            self.session_id = str(there.get("session_id") or self.session_id)
            return await self.get(f"{path}/{named(self.session_id)}/creatures") or []

    async def _merged_into(self, path: str) -> dict:
        try:
            return await self.get(f"{path}/{named(self.session_id)}") or {}
        except RemoteError as exc:
            if exc.status != 404:
                raise
            raise NotRunning(await self._where_it_is()) from exc

    async def _where_it_is(self) -> Absence | None:
        """The machine the session is on, while that is away or starts it again."""
        try:
            status = await self.get("/api/lab/status") or {}
        except RemoteError:
            return None
        machines = [*(status.get("away") or ()), *(status.get("returning") or ())]
        return session_away(machines, self.session_id)

    async def refresh_creatures(self, announce: bool = True) -> None:
        """Reads who is in the session, and its channels."""
        async with self._refreshing:
            await self._refresh(announce)

    def tell_asked(self, kinds: Iterable[str]) -> None:
        """Have the lists of ``kinds`` read again."""
        if changed := set(kinds):
            self.asked |= changed
            self.asked_news.set()

    async def _refresh(self, announce: bool) -> None:
        session = self.session_id
        try:
            listed = await self._members()
        except NotRunning as exc:
            for creature in self.creatures.values():
                creature.left(exc.away)
            if announce and self.running:
                self.running = False
                self.on_state("warning", str(exc))
            raise
        self.running = True
        seen, met = set(), []
        if self.session_id != session:
            self._moved = self._changed = True
        for info in listed:
            cid = str(info.get("creature_id") or info.get("agent_id") or "")
            if not cid:
                continue
            seen.add(cid)
            self.moved.pop(cid, None)
            if (creature := self.creatures.get(cid)) is not None:
                was_away = absence_of(creature) is not None
                before = creature.name, creature.hearing
                creature.update(info)
                if (creature.name, creature.hearing) != before:
                    self._changed = True
                away = absence_of(creature) is not None
                if away:
                    creature.agent.processing = False
                elif was_away or not self.connected:
                    # else the frames say so
                    creature.agent.processing = in_turn(info)
                if not away and (was_away or cid in self._unread):
                    self.spawn(self._later(self._read(creature)))
                self._moved = self._moved or away != was_away
            else:
                self.creatures[cid] = creature = RemoteCreature(self, info)
                self._changed = True
                if self.connected:
                    self._early.setdefault(creature.name, deque())
                    met.append(creature)
        gone = [c for c in self.creatures.values() if c.creature_id not in seen]
        for creature, there in zip(
            gone, await asyncio.gather(*map(self._other_session, gone))
        ):
            if there is not None:
                self.moved[creature.creature_id] = there
            self.creatures.pop(creature.creature_id, None)
            # the socket may be the one of a creature that left
            self._moved = True
        try:
            channels = await self.get(
                f"/api/sessions/topology/{named(self.session_id)}/channels"
            )
        except RemoteError:
            channels = self.channels
        names = {c.get("name") for c in self.channels}
        self.channels = [c for c in channels or [] if c.get("name")]
        there = {c["name"] for c in self.channels}
        for c in self.channels:
            said = self.channel_history.setdefault(c["name"], [])
            for former in {*(c.get("former_names") or ())} - there:
                said[:0] = self.channel_history.pop(former, [])
        self._moved = self._moved or names != {c.get("name") for c in self.channels}
        order = await self._order_now()
        self._changed, self.order = self._changed or order != self.order, order
        moved, changed = self._moved, self._changed
        self._moved = self._changed = False
        if (moved or changed) and announce:
            self._publish(
                EngineEvent(EventKind.TOPOLOGY_CHANGED, graph_id=self.session_id)
            )
            self._rejoin_wanted = self._rejoin_wanted or moved
        for creature in met:
            self.spawn(self._meet(creature))
        if self._rejoin_wanted and self.connected and not self._busy():
            # the socket hears the channels it was opened with: open it again (between
            # turns, so no streamed reply is cut)
            self._rejoin_wanted = False
            self._rejoining = True
            self.spawn(self.drop())

    async def _order_now(self) -> dict[str, list[str]]:
        """How the lists of the session are arranged; as before when that is not told."""
        try:
            path = f"/api/sessions/topology/{named(self.session_id)}/order"
            return await self.get(path) or {}
        except RemoteError:
            return self.order

    def read_again(self) -> None:
        """Draw what the server's history has now, between two turns."""
        self._rejoin_wanted = True
        self.spawn(self.follow_members())

    async def _other_session(self, creature: RemoteCreature) -> Moved | None:
        """The session that holds a creature which is no longer in this one."""
        try:
            there = (
                await self.get(f"/api/sessions/active/{named(creature.creature_id)}")
                or {}
            )
        except RemoteError:
            return None
        session_id = str(there.get("session_id") or "")
        if session_id in ("", self.session_id):
            return None
        here = {c.get("name") for c in self.channels}
        channels = [
            c["name"]
            for c in there.get("channels") or []
            if c.get("name") in here and not c.get("direct")
        ]
        return Moved(creature.name, session_id, channels)

    async def history(
        self, creature: RemoteCreature, anew: bool = True, turns: int = 0
    ) -> list[dict]:
        """The creature's recorded events as far back as they are held, for drawing its
        transcript and its versions: read ``anew``, or only what came since; with ``turns``
        further back until so many turns are held. While its machine is away: what the
        server keeps of it, or else what was read before."""
        held = creature.agent.session_store
        path = f"/api/sessions/{named(self.session_id)}/creatures/{named(creature.creature_id)}/history"

        async def ask(before: str | None) -> dict:
            params: dict[str, Any] = {"limit": HISTORY_LIMIT, "shared_paths": True}
            if before:
                params["before"] = before
            body = await self.get(path, **params) or {}
            if body.get("events") and body.get("history_page"):
                body["events"] = whole_paths(body)
            for event in body.get("events") or ():
                # pictures in tool results: fetched in so a redraw draws them
                data = (
                    event.get("data") if isinstance(event.get("data"), dict) else event
                )
                if isinstance(data.get("output"), list):
                    data["output"] = await self.inline_parts(data["output"])
                data.update(with_its_machine(data, creature.home))
            return body

        try:
            if turns:
                await held.read_back(ask, turns)
            else:
                held.current = False
                await held.read(ask, anew)
                held.current = True
                self.undrawn.discard(creature.creature_id)
                creature.agent._branch_view = dict(held.branches)
                if held.in_turn is not None:
                    creature.agent.processing = held.in_turn
                if held.answered or absence_of(creature) is not None:
                    held.answered = await self.answers_held(creature)
        except RemoteError as exc:
            if exc.status is None or self.node.sentence:
                # drawn once the creatures answer
                self.undrawn.add(creature.creature_id)
            elif absence_of(creature) is None:
                self.on_state(
                    "warning",
                    say(
                        "history of {name} not read: {why}", name=creature.name, why=exc
                    ),
                )
        self.outbox.known({str(event.get("pending_id")) for event in held.events})
        return list(held.events)

    async def answers_held(self, creature: RemoteCreature) -> set[str]:
        """The questions of a creature whose answers the server holds for its machine."""
        cid = creature.creature_id
        body = await self.get(
            f"/api/sessions/{named(self.session_id)}/creatures/{named(cid)}/input"
        )
        return {str(one["event_id"]) for one in (body or {}).get("answers") or ()}

    def events(self, event_filter: Any = None) -> AsyncIterator[EngineEvent]:
        async def follow() -> AsyncIterator[EngineEvent]:
            # registered once iterated, removed when the iteration ends
            queue: asyncio.Queue = asyncio.Queue()
            self._subscribers.append((event_filter, queue))
            try:
                while True:
                    yield await queue.get()
            finally:
                self._subscribers[:] = [
                    s for s in self._subscribers if s[1] is not queue
                ]

        return follow()

    def _publish(self, ev: EngineEvent) -> None:
        for event_filter, queue in self._subscribers:
            if event_filter is None or event_filter.matches(ev):
                queue.put_nowait(ev)

    async def read_media(self, url: str) -> bytes | None:
        """A file of the session that the server serves; None when it cannot be read."""
        try:
            response = await self.http.get(url)
        except httpx.HTTPError:
            return None
        return response.content if response.status_code < 400 else None

    async def inline_media(self, url: str) -> str:
        """A picture the server serves (``/api/...``) as a data URL (cached); the URL itself
        when it cannot be fetched or is too large."""
        if not url.startswith("/"):
            return url
        if url in self._media:
            return self._media[url]
        try:
            response = await self.http.get(url)
            data = response.content if response.status_code < 400 else b""
        except httpx.HTTPError:
            data = b""
        kind = response.headers.get("content-type", "") if data else ""
        if not data or len(data) > MEDIA_MAX_BYTES or not kind.startswith("image/"):
            return url
        inlined = f"data:{kind.split(';')[0]};base64,{base64.b64encode(data).decode()}"
        self._media[url] = inlined
        return inlined

    def _busy(self) -> bool:
        return any(c.agent.processing for c in self.creatures.values())

    def send_frame(self, frame: dict, text: str = "", ready: bool = True) -> Letter:
        """Sent in order once the socket is up; ``text`` is what the user typed for it."""
        return self.outbox.put(frame, text, ready)

    async def finish(self, seconds: float) -> list[str]:
        """Waits at most so long until the server has all that was said here; what the user
        typed that it is not known to have."""
        ends = asyncio.get_running_loop().time() + seconds
        while len(self.outbox) and asyncio.get_running_loop().time() < ends:
            await asyncio.sleep(0.05)
        return self.outbox.texts

    # -- the socket -----------------------------------------------------

    def socket_url(self, path: str) -> str:
        scheme = "wss" if self.base_url.startswith("https") else "ws"
        return f"{scheme}://{self.base_url.split('://', 1)[-1]}{path}"

    async def socket_options(self) -> dict[str, Any]:
        """What a socket of the server is opened with."""
        return {
            **await to_socket(self.base_url),
            "subprotocols": self._way.protocols,
            "additional_headers": {**self._way.cookies, **self._app.headers},
            # leaving does not wait long for a server that is out of reach
            "close_timeout": 1,
        }

    def _chat_url(self) -> str:
        first = next(iter(self._present() or self.creatures.values())).creature_id
        path = f"/ws/sessions/{named(self.session_id)}/creatures/{named(first)}/chat?groups=1"
        return self.socket_url(path)

    async def run(self) -> None:
        """Keeps the socket up until :meth:`close`, reconnecting after a drop."""
        failures = 0
        first = True
        followed = (self._poll(), self.line.watch())
        beside = [asyncio.create_task(one) for one in followed]
        news = asyncio.create_task(follow_news(self))
        try:
            while not self._closed:
                part_lost = False
                try:
                    if self.line.lost:
                        self._again.set()
                        self._again = asyncio.Event()
                    if not first:
                        # the creature the socket names may have left meanwhile
                        await asyncio.wait_for(self.refresh_creatures(), TRY_SECONDS)
                    if not self.creatures:
                        raise RemoteError(say("the session has no creatures left"))
                    async with ws_connect(
                        self._chat_url(),
                        **await self.socket_options(),
                        max_size=None,
                        max_queue=None,
                        open_timeout=TRY_SECONDS,
                        ping_interval=None,
                    ) as ws:
                        self.connected, failures = True, 0
                        self.line.heard()
                        self._gone.clear()
                        # opened now: it hears every channel
                        self._rejoin_wanted = False
                        # ktui draws kt.ui blocks and widgets: the model may use them
                        await ws.send(
                            json.dumps(
                                {"type": "client_hello", "renderers": {"kt.ui": 1}}
                            )
                        )
                        await self._redraw(ws)
                        if self.line.lost:
                            self.line.back()
                            # its socket may be of a moment in which the line was there
                            news.cancel()
                            news = asyncio.create_task(follow_news(self))
                        self._rejoining = first = False
                        await self._serve(ws)
                except (
                    OSError,
                    asyncio.TimeoutError,
                    ConnectionClosed,
                    InvalidHandshake,
                    RemoteError,
                ) as exc:
                    logger.debug("remote socket dropped", error=str(exc))
                    close = getattr(exc, "rcvd", None)
                    if close is not None and close.reason in (TEAM_CHANGED, NODE_LOST):
                        self._rejoining = True
                        part_lost = close.reason == NODE_LOST
                    self.line.refused = _refusal(exc)
                if self._closed:
                    break
                # a drop asked for is a loss when it cannot be opened again, and so is a
                # line that went before it was open for the first time
                never_open = not self.connected and not self.line.lost
                if self.connected != self._rejoining or never_open:
                    self._gone.set()
                    self._old_clients.append(self.http)
                    self.http = self._client()
                    self.line.drop()
                    # its socket went the same way, and may not notice for long
                    news.cancel()
                    news = asyncio.create_task(follow_news(self))
                if not self.connected:
                    # an attempt failed: whatever comes next is a real reconnect
                    self._rejoining = first = False
                self.connected = False
                self._early.clear()
                if self._rejoining:
                    if part_lost:
                        await self._pause(RETRY_PAUSES[0])
                    continue
                await self._pause(RETRY_PAUSES[min(failures, len(RETRY_PAUSES) - 1)])
                failures += 1
        finally:
            for task in (*beside, news):
                task.cancel()

    async def _pause(self, seconds: float) -> None:
        """Before the next attempt, which comes at once when the user sends something."""
        ends = (self._closing.wait(), self.outbox.wait_for_news())
        waits = [asyncio.ensure_future(one) for one in ends]
        try:
            await asyncio.wait(
                waits, timeout=seconds, return_when=asyncio.FIRST_COMPLETED
            )
        finally:
            for one in waits:
                one.cancel()

    async def _redraw(self, ws: Any) -> None:
        """Draw what the server's history has now; the link stays up regardless.

        Raises :class:`LineLost` when ``ws`` goes meanwhile: what is still asked for came
        the same way, and is not waited for.
        """
        if self.on_connect is None:
            return
        life = asyncio.create_task(self._ask_for_life(ws))
        gone = asyncio.create_task(ws.wait_closed())
        try:
            with self.line.doing(say("reading the conversation…")):
                drawn = asyncio.ensure_future(self.on_connect())
                if not await _done_before(drawn, gone):
                    raise LineLost()
                drawn.result()
        except LineLost:
            raise
        except Exception as exc:
            logger.warning("remote redraw failed", error=str(exc), exc_info=True)
        finally:
            life.cancel()
            gone.cancel()

    async def _serve(self, ws: Any) -> None:
        self._ws = ws
        self.outbox.send_again()
        self.line.heard()
        self.line.up = True
        tasks = [
            asyncio.create_task(one)
            for one in (self._send_loop(ws), self._ask_for_life(ws))
        ]
        try:
            async for raw in ws:
                self.line.heard()
                try:
                    frame = json.loads(raw)
                except ValueError:
                    continue
                if isinstance(frame, dict):
                    if frame.get("type") == "attached":
                        # What came before this frame is in the history only.
                        await self._redraw(ws)
                        continue
                    together = frame.get("type") == "frames"
                    for one in frame["frames"] if together else (frame,):
                        try:
                            await self.dispatch(one)
                        except Exception as exc:  # one bad frame must not drop the link
                            logger.warning(
                                "remote frame failed", error=str(exc), exc_info=True
                            )
        finally:
            self.line.up = False
            for task in tasks:
                task.cancel()

    async def _send_loop(self, ws: Any) -> None:
        with contextlib.suppress(ConnectionClosed):
            while True:
                letter = await self.outbox.next()
                text = json.dumps(letter.frame, default=str)
                if len(text) <= PIECE:
                    await ws.send(text)
                else:
                    with self.line.sending(len(text)) as transfer:
                        await ws.send(
                            in_pieces(ws, text, partial(self._came, transfer))
                        )
                self.outbox.went(letter)

    def _came(self, transfer: Any, count: int) -> None:
        transfer.came(count)
        self.line.heard()

    async def _ask_for_life(self, ws: Any) -> None:
        """Ends a connection whose server says nothing, not even when it is asked."""
        asking: asyncio.Task | None = None
        try:
            while self.line.silent < GIVE_UP_AFTER:
                await asyncio.sleep(ASK_AFTER / 3)
                if self.line.silent >= ASK_AFTER and (asking is None or asking.done()):
                    asking = asyncio.create_task(self._ask(ws))
            ws.transport.abort()
        finally:
            if asking is not None:
                asking.cancel()

    async def _ask(self, ws: Any) -> None:
        with contextlib.suppress(ConnectionClosed):
            await (await ws.ping())
            self.line.heard()

    async def follow_members(self) -> None:
        """Reads who is in the session; that it does not run is told by the reading."""
        await self._while_the_line_holds(self.refresh_creatures())

    async def look(self) -> None:
        """Reads who is in the session and what each creature has set, made elsewhere too."""
        self._looked_at = asyncio.get_running_loop().time()
        await self._quiet(self.follow_members())
        await asyncio.gather(
            *(c.agent.load_state() for c in self._present()), return_exceptions=True
        )

    async def _poll(self) -> None:
        """Looks on every beat, or seldom while the server says what changed.

        Notes, folders and variables set elsewhere between two turns are not told.
        """
        while not self._closed:
            await asyncio.sleep(POLL_SECONDS)
            silent = asyncio.get_running_loop().time() - self._looked_at
            if self.connected and (not self.hears or silent >= SELDOM_SECONDS):
                await self.look()

    async def drop(self) -> None:
        """Closes the socket as a network drop would (it is opened again)."""
        if self._ws is not None:
            await self._ws.close()

    async def close(self) -> None:
        self._closed = True
        self._closing.set()
        await self.drop()
        for task in list(self._tasks):
            task.cancel()
        for client in (*self._old_clients, self.http):
            await client.aclose()


async def _comes_before(asked: asyncio.Future, event: asyncio.Event) -> bool:
    """Whether ``asked`` is done before ``event`` is set; else it is given up."""
    waits = asyncio.ensure_future(event.wait())
    try:
        return await _done_before(asked, waits)
    finally:
        waits.cancel()


async def _done_before(asked: asyncio.Future, other: asyncio.Future) -> bool:
    """Whether ``asked`` is done before ``other``; else it is given up."""
    try:
        await asyncio.wait({asked, other}, return_when=asyncio.FIRST_COMPLETED)
        return asked.done()
    finally:
        asked.cancel()


def _refusal(exc: Exception) -> str:
    """What the server answered when it does not know who asks."""
    status = getattr(exc, "status", None)
    if isinstance(exc, InvalidStatus):
        status = exc.response.status_code
    return str(status) if status == 401 else ""
