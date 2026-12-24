"""ktui as a client of a KT server (``kt serve`` / ``kt web``): one session that runs there,
driven like a local one.

:class:`RemoteSession` reads the session's creatures and channels over REST, opens the chat
socket (``/ws/sessions/{sid}/creatures/{cid}/chat``, which carries every creature of the
graph) and turns its frames into the calls a creature's output makes, so ktui's own output
module draws them. Messages, replies to questions and approvals go back as socket frames;
interrupt, stop, background, model and folder switches and commands as REST calls (the
stand-ins in ``remote_proxies.py``).

A dropped connection is retried with a growing pause; once back, every transcript is drawn
again from the server's history and live frames go on (running jobs come back with it).
"""

import asyncio
import contextlib
import base64
import json
from collections import deque
from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
from websockets.asyncio.client import connect as ws_connect
from websockets.exceptions import ConnectionClosed, InvalidHandshake

from kohakuterrarium.builtins.ktui.absence import (
    Absence,
    absence_of,
    session_away,
)
from kohakuterrarium.builtins.ktui.app_pass import AppPass
from kohakuterrarium.builtins.ktui.remote_errors import (
    NotRunning,
    RemoteError,
    Unanswered,
)
from kohakuterrarium.builtins.ktui.remote_frames import FrameDispatch
from kohakuterrarium.builtins.ktui.remote_news import follow_news
from kohakuterrarium.builtins.ktui.remote_proxies import (
    RemoteCreature,
    RemoteEngine,
    in_turn,
)
from kohakuterrarium.builtins.ktui.servers import server_token
from kohakuterrarium.builtins.ktui.splits import Moved
from kohakuterrarium.builtins.ktui.words import said_by_server, say
from kohakuterrarium.session.history.page_paths import whole_paths
from kohakuterrarium.studio.attach.io import TEAM_CHANGED
from kohakuterrarium.terrarium.events import EngineEvent, EventKind
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

HISTORY_LIMIT = 400
# a picture larger than this stays a link
MEDIA_MAX_BYTES = 8 * 1024 * 1024
RETRY_PAUSES = (1.0, 2.0, 4.0, 8.0, 15.0)
POLL_SECONDS = 5.0


class RemoteSession(FrameDispatch):
    def __init__(self, base_url: str, session_id: str, token: str | None = None):
        super().__init__()
        self.base_url = base_url.rstrip("/")
        self.session_id = session_id
        self.token = token if token is not None else server_token()
        headers = {"X-KT-Host-Token": self.token} if self.token else {}
        self._app = AppPass(self.base_url)
        self.http = httpx.AsyncClient(
            base_url=self.base_url, headers=headers, timeout=30, auth=self._app
        )
        self.engine = RemoteEngine(self)
        self.creatures: dict[str, RemoteCreature] = {}
        self.channels: list[dict] = []
        self.channel_history: dict[str, list[dict]] = {}
        # creatures that were here and go on in another session of the server, by id
        self.moved: dict[str, Moved] = {}
        self.connected = False
        # frames to send; one leaves only once the socket took it (kept across a drop)
        self._outbox: deque[dict] = deque()
        self._has_mail = asyncio.Event()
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
        # whether the server runs the session
        self.running = True
        # set by the launcher: told about errors; told that the connection went or is back;
        # draws the conversations before the first frame of a connection
        self.on_state: Callable[[str, str], None] = lambda level, text: None
        self.on_link: Callable[[str, str], None] = lambda level, text: None
        self.on_connect: Callable[[], Any] | None = None
        # told the id of a message that the server did not take
        self.on_refused: Callable[[str], Any] = lambda pending_id: None

    # -- REST -----------------------------------------------------------

    async def _call(
        self,
        method: str,
        path: str,
        body: Any = None,
        timeout: Any = 30,
        params: dict[str, str] | None = None,
    ) -> Any:
        response = await self._request(method, path, body, timeout, params)
        try:
            return response.json()
        except ValueError:
            return None

    async def _request(
        self,
        method: str,
        path: str,
        body: Any = None,
        timeout: Any = 30,
        params: dict[str, str] | None = None,
    ) -> httpx.Response:
        try:
            response = await self.http.request(
                method, path, json=body, timeout=timeout, params=params
            )
        except httpx.HTTPError as exc:
            raise RemoteError(say("server not reachable: {why}", why=exc)) from exc
        if response.status_code >= 400:
            try:
                said = response.json()
                detail = said.get("detail")
            except Exception:
                said, detail = {}, response.text
            if said.get("code") and said.get("machine"):
                raise Unanswered(said_by_server(str(detail)), response.status_code)
            if isinstance(detail, dict):
                detail = detail.get("message") or detail
            raise RemoteError(said_by_server(str(detail)), response.status_code)
        return response

    async def get(self, path: str, **params: Any) -> Any:
        if params:
            path = f"{path}?{httpx.QueryParams(params)}"
        return await self._call("GET", path)

    async def export(self, agent: str, fmt: str) -> str:
        """The full recorded conversation of one creature, as the server's viewer saves it."""
        query = httpx.QueryParams({"format": fmt, "agent": agent})
        path = f"/api/sessions/{self.session_id}/export?{query}"
        return (await self._request("GET", path, timeout=120)).text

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

    # -- the session ----------------------------------------------------

    async def open(self) -> None:
        """Reads the session (creatures, channels and their history, commands)."""
        await self.refresh_creatures(announce=False)
        if not self.creatures:
            raise RemoteError(
                say("session {session_id} has no creatures", session_id=self.session_id)
            )
        await asyncio.gather(*map(self._read, self._present()))

    def _present(self) -> list[RemoteCreature]:
        """The creatures whose machine is there."""
        return [c for c in self.creatures.values() if absence_of(c) is None]

    async def _read(self, creature: RemoteCreature) -> None:
        agent = creature.agent
        await asyncio.gather(agent.load_commands(), agent.load_state())

    async def _members(self) -> list[dict]:
        """The creatures of the session; of the one it is part of once a merge ended it."""
        path = "/api/sessions/active"
        try:
            return await self.get(f"{path}/{self.session_id}/creatures") or []
        except RemoteError as exc:
            if exc.status != 404:
                raise
            there = await self._merged_into(path)
            self.session_id = str(there.get("session_id") or self.session_id)
            return await self.get(f"{path}/{self.session_id}/creatures") or []

    async def _merged_into(self, path: str) -> dict:
        try:
            return await self.get(f"{path}/{self.session_id}") or {}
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

    async def _refresh(self, announce: bool) -> None:
        before = self.session_id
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
        moved = changed = self.session_id != before
        for info in listed:
            cid = str(info.get("creature_id") or info.get("agent_id") or "")
            if not cid:
                continue
            seen.add(cid)
            self.moved.pop(cid, None)
            if (creature := self.creatures.get(cid)) is not None:
                was_away = absence_of(creature) is not None
                creature.update(info)
                away = absence_of(creature) is not None
                if away:
                    creature.agent.processing = False
                elif not self.connected:
                    # while it is, the frames say so
                    creature.agent.processing = in_turn(info)
                if was_away and not away:
                    self.spawn(self._read(creature))
                moved = moved or away != was_away
            else:
                self.creatures[cid] = creature = RemoteCreature(self, info)
                changed = True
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
            moved = True
        try:
            channels = await self.get(
                f"/api/sessions/topology/{self.session_id}/channels"
            )
        except RemoteError:
            channels = []
        names = {c.get("name") for c in self.channels}
        self.channels = [c for c in channels or [] if c.get("name")]
        for c in self.channels:
            self.channel_history.setdefault(c["name"], [])
        moved = moved or names != {c.get("name") for c in self.channels}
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

    def read_again(self) -> None:
        """Draw what the server's history has now, between two turns."""
        self._rejoin_wanted = True
        self.spawn(self.follow_members())

    async def _other_session(self, creature: RemoteCreature) -> Moved | None:
        """The session that holds a creature which is no longer in this one."""
        try:
            there = await self.get(f"/api/sessions/active/{creature.creature_id}") or {}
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
        path = (
            f"/api/sessions/{self.session_id}/creatures/{creature.creature_id}/history"
        )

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
            return body

        try:
            if turns:
                await held.read_back(ask, turns)
            else:
                await held.read(ask, anew)
                creature.agent._branch_view = dict(held.branches)
        except RemoteError as exc:
            if absence_of(creature) is None:
                self.on_state(
                    "warning",
                    say(
                        "history of {name} not read: {why}", name=creature.name, why=exc
                    ),
                )
        return list(held.events)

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

    def send_frame(self, frame: dict) -> None:
        """Queued while disconnected; sent in order once the socket is up."""
        self._outbox.append(frame)
        self._has_mail.set()

    # -- the socket -----------------------------------------------------

    def socket_url(self, path: str) -> str:
        scheme = "wss" if self.base_url.startswith("https") else "ws"
        return f"{scheme}://{self.base_url.split('://', 1)[-1]}{path}"

    def protocols(self) -> list[str] | None:
        return [f"kt-token.{self.token}"] if self.token else None

    def socket_options(self) -> dict[str, Any]:
        """What a socket of the server is opened with."""
        return {
            "subprotocols": self.protocols(),
            "additional_headers": self._app.headers,
        }

    def _chat_url(self) -> str:
        first = next(iter(self._present() or self.creatures.values())).creature_id
        return self.socket_url(f"/ws/sessions/{self.session_id}/creatures/{first}/chat")

    async def run(self) -> None:
        """Keeps the socket up until :meth:`close`, reconnecting after a drop."""
        failures = 0
        first = True
        beside = [asyncio.create_task(one) for one in (self._poll(), follow_news(self))]
        try:
            while not self._closed:
                try:
                    if not first:
                        # the creature the socket names may have left meanwhile
                        await self.refresh_creatures()
                    if not self.creatures:
                        raise RemoteError(say("the session has no creatures left"))
                    async with ws_connect(
                        self._chat_url(), **self.socket_options(), max_size=None
                    ) as ws:
                        self.connected, failures = True, 0
                        # opened now: it hears every channel
                        self._rejoin_wanted = False
                        # ktui draws kt.ui blocks and widgets: the model may use them
                        await ws.send(
                            json.dumps(
                                {"type": "client_hello", "renderers": {"kt.ui": 1}}
                            )
                        )
                        if not first and not self._rejoining:
                            self.on_link("success", say("reconnected"))
                        self._rejoining = False
                        await self._redraw()
                        first = False
                        await self._serve(ws)
                except (
                    OSError,
                    ConnectionClosed,
                    InvalidHandshake,
                    RemoteError,
                ) as exc:
                    logger.debug("remote socket dropped", error=str(exc))
                    close = getattr(exc, "rcvd", None)
                    if close is not None and close.reason == TEAM_CHANGED:
                        self._rejoining = True
                if self._closed:
                    break
                if self.connected and not self._rejoining:
                    self.on_link("warning", say("connection lost · reconnecting…"))
                if not self.connected:
                    # an attempt failed: whatever comes next is a real reconnect
                    self._rejoining = False
                self.connected = False
                self._early.clear()
                if self._rejoining:
                    continue
                pause = RETRY_PAUSES[min(failures, len(RETRY_PAUSES) - 1)]
                try:
                    await asyncio.wait_for(self._closing.wait(), pause)
                except asyncio.TimeoutError:
                    pass
                failures += 1
        finally:
            for task in beside:
                task.cancel()

    async def _redraw(self) -> None:
        """Draw what the server's history has now; the link stays up regardless."""
        if self.on_connect is None:
            return
        try:
            await self.on_connect()
        except Exception as exc:
            logger.warning("remote redraw failed", error=str(exc), exc_info=True)

    async def _serve(self, ws: Any) -> None:
        self._ws = ws
        sender = asyncio.get_running_loop().create_task(self._send_loop(ws))
        try:
            async for raw in ws:
                try:
                    frame = json.loads(raw)
                except ValueError:
                    continue
                if isinstance(frame, dict):
                    if frame.get("type") == "attached":
                        # What came before this frame is in the history only.
                        await self._redraw()
                        continue
                    try:
                        await self.dispatch(frame)
                    except Exception as exc:  # one bad frame must not drop the link
                        logger.warning(
                            "remote frame failed", error=str(exc), exc_info=True
                        )
        finally:
            sender.cancel()

    async def _send_loop(self, ws: Any) -> None:
        while True:
            while not self._outbox:
                self._has_mail.clear()
                await self._has_mail.wait()
            frame = self._outbox[0]
            try:
                await ws.send(json.dumps(frame, default=str))
            except ConnectionClosed:
                # still first in line: sent after the reconnect
                return
            self._outbox.popleft()

    async def follow_members(self) -> None:
        with contextlib.suppress(NotRunning):
            await self.refresh_creatures()

    async def _poll(self) -> None:
        """Creatures joining or leaving, model and folder changes made elsewhere."""
        while not self._closed:
            await asyncio.sleep(POLL_SECONDS)
            if self.connected:
                await self._quiet(self.follow_members())
                await asyncio.gather(
                    *(c.agent.load_state() for c in self._present()),
                    return_exceptions=True,
                )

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
        await self.http.aclose()
