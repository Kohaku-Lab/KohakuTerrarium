"""WebSocket that tells a page when one of its lists changed.

The page names the kinds it shows; on a fixed beat the server reads those that may have
changed (``sources.py``) with the functions below the HTTP routes, for the same user,
and sends the kinds whose answer differs. It carries no content, only a stamp of each: the page asks the
normal route, and after a gap only for the kinds that have another stamp than before, or
for all when another run of the server answers.
Kinds are read side by side; a slow one holds up neither the others nor ``alive``.
The lists of running sessions are also read when a session of the user began, ended or
changed members; one session and the open conversations also when an engine tells of
a turn: that it began, asks the user, goes on or ended. What the user sets is read when a
request that changes something is done; its beat is for what is set without one, in a file
or by a creature in the middle of a turn.

Wire format:

    client: {"watch": ["open_sessions", "session:<id>", ...]}   replaces the set
            with "quiet": true, from a page nobody sees, they are read at news of
            sessions, turns and requests, and else only every QUIET_BEATS
    server: {"type": "watching", "kinds": [...], "stamps": {kind: "..."}, "run": "..."}
                                       changes of these are seen from here on;
                                       sent again when a slow kind joins;
                                       "run" is another one after each start of the server
    server: {"type": "changed", "kinds": [...], "stamps": {kind: "..."}}
                                       at most once per beat, and at news of sessions
    server: {"type": "alive"}                      after ALIVE_SECONDS of silence
    client: {"here": {"device", "front", "sessions", "idle"}}
                                       where the user is, when that changed (api/push)
    server: {"type": "here", "ask": n}             asks for it; the answer has "answer": n
"""

import asyncio
import hashlib
import json
import math
import uuid
from collections.abc import Awaitable, Callable, Collection, Iterable
from dataclasses import dataclass, field, replace
from typing import Any
from urllib.parse import unquote

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.answers.errors import kt_error_status
from kohakuterrarium.api.auth import User, get_optional_user
from kohakuterrarium.api.auth.accounts_mark import accounts_mark
from kohakuterrarium.api.auth.dependencies import get_auth_config, is_operator
from kohakuterrarium.api.auth.gates.subprotocol import accept_with_auth_echo
from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.deps import get_node, get_service
from kohakuterrarium.api.given.inbox import given_to
from kohakuterrarium.api.push.pages import OpenPage
from kohakuterrarium.api.managers.keeper import managers_of
from kohakuterrarium.api.routes.gems.gems import get_gems
from kohakuterrarium.api.routes.identity.audit import audit_of
from kohakuterrarium.api.routes.machines.nodes import node_rows, nodes_service
from kohakuterrarium.api.routes.metrics import read_metrics
from kohakuterrarium.api.routes.own_node import shown_state
from kohakuterrarium.api.routes.persistence.lists.converting import converting_rows
from kohakuterrarium.api.routes.persistence.lists.open_sessions import (
    refreshed_open_list,
)
from kohakuterrarium.api.routes.persistence.pearls import pearls_mark
from kohakuterrarium.api.routes.persistence.projects.listing import project_rows
from kohakuterrarium.api.routes.persistence.restore_state import failed_on_workers
from kohakuterrarium.api.routes.sessions_v2._helpers import resolve_creature_id
from kohakuterrarium.api.routes.sessions_v2.active import (
    active_session_row,
    active_session_rows,
)
from kohakuterrarium.api.routes.sessions_v2.creatures.memory import read_memory
from kohakuterrarium.api.routes.sessions_v2.drives import (
    drive_principal,
    drive_rows,
    get_drive,
    list_audit,
    list_deliveries,
    list_progress,
)
from kohakuterrarium.api.routes.sessions_v2.guests import guests_of
from kohakuterrarium.api.routes.symbionts import get_symbionts, symbiont_rows
from kohakuterrarium.api.ws.sources import (
    BROKEN_OFF,
    FOLDERS,
    LINKS,
    PACKAGES,
    PREFS,
    PROCESS,
    PROJECTS,
    RUNS,
    SAVED,
    SETTINGS,
    Marks,
    Shown,
    choice_files,
    is_empty,
)
from kohakuterrarium.errors import KTError
from kohakuterrarium.packages.in_use import times_forgotten
from kohakuterrarium.packages.walk import packages_fingerprint
from kohakuterrarium.session.run_state import STOP_CRASH, STOP_ELSEWHERE
from kohakuterrarium.studio.attach.held_inputs import held_now
from kohakuterrarium.studio.identity.changed import settings_stamp
from kohakuterrarium.studio.identity.ui_prefs import load_prefs, set_everywhere
from kohakuterrarium.studio.manage.calling import rooms
from kohakuterrarium.studio.node.sessions.news import SessionNews
from kohakuterrarium.studio.persistence.projects import session_marks
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.look import Look, one_look
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.found_at import moment, reading

newer_stamp = deferred("kohakuterrarium.packages.installed.newer:stamp")
stamp_of = deferred("kohakuterrarium.studio.sessions.pearls.reading:stamp_of")

logger = get_logger(__name__)
router = APIRouter()

BEAT_SECONDS = 4.0
ALIVE_SECONDS = 20.0
# Of so many beats the kinds of a page nobody sees are read on one.
QUIET_BEATS = 8
# Of so many beats a kind is read on one that hears of nearly all of its changes, or
# when nothing it is made of has moved.
SELDOM = 16
# How long a beat waits for its readings; later ones count on the next beat.
SETTLE_SECONDS = 0.5
# At least this long between two readings for news of sessions and turns.
NEWS_SECONDS = 0.5
# So old may a beat find what the beat of another window has read.
SHARED_SECONDS = BEAT_SECONDS / 2
MAX_KINDS = 64
_FEW = 32
_STOPPED_BY_ITSELF = (STOP_CRASH, STOP_ELSEWHERE)
_MAX_KIND_LENGTH = 512
# Among what the client sends: the node process has news.
_NEWS = object()


@dataclass(frozen=True)
class _WhereAreYou:
    """Among what the client sends: the page is to say whether the user is at it."""

    number: int


# What only counts up says nothing about another run of the server.
_THIS_RUN = uuid.uuid4().hex
# So much of a page of a manager is watched, as it asks for.
_DIARY = 40
_LINES = 50


@dataclass(frozen=True)
class Caller:
    """Whose lists a socket watches, resolved like an HTTP request of that user."""

    websocket: WebSocket
    user: User | None
    folders: SessionFolders
    principal: tuple
    # How old a reading may be that another window of the user began.
    within: float = 0.0
    shown: Shown = field(default_factory=Shown)

    @property
    def user_id(self) -> int | None:
        return self.user.id if self.user is not None else None

    def service(self) -> TerrariumService:
        """The caller's service now; an account's engine can be replaced over time."""
        return get_service(self.websocket, self.user)


async def _runtime_graph(caller: Caller, _: str) -> Any:
    return (await caller.service().runtime_graph_snapshot()).get("graphs")


async def _active_sessions(caller: Caller, _: str) -> Any:
    return await active_session_rows(caller.service())


async def _open_sessions(caller: Caller, _: str) -> Any:
    kept = await refreshed_open_list(
        caller.service(),
        caller.folders,
        caller.user_id,
        app=caller.websocket.app,
        within=caller.within,
    )
    caller.shown.folders["open_sessions"] = {
        row["pwd"] for row in kept.rows if row["pwd"] and row["pwd_exists"] is not None
    }
    caller.shown.broken_off = {
        row["saved_name"]
        for row in kept.rows
        if row.get("stop_reason") in _STOPPED_BY_ITSELF
    }
    return kept.mark


async def _session(caller: Caller, session_id: str) -> Any:
    try:
        return await active_session_row(caller.service(), session_id)
    except KeyError:
        return None


async def _modules(caller: Caller, address: str) -> Any:
    """The settings of a creature and what each of them can do now, on its machine."""
    return await _of_creature(caller, address, caller.service().list_modules)


async def _triggers(caller: Caller, address: str) -> Any:
    return await _of_creature(caller, address, caller.service().list_triggers)


async def _memory(caller: Caller, address: str) -> Any:
    names = _parts(address, 2)
    if names is None:
        return None
    session_id, creature = names
    return await read_memory(session_id, creature, caller.service())


async def _of_creature(
    caller: Caller, address: str, ask: Callable[[str], Awaitable[Any]]
) -> Any:
    """What ``ask`` says of the creature in ``address``; None when there is none."""
    names = _parts(address, 2)
    if names is None:
        return None
    session_id, creature = names
    try:
        return await ask(
            await resolve_creature_id(caller.service(), creature, session_id)
        )
    except KeyError:
        return None


async def _held(caller: Caller, _: str) -> Any:
    return held_now(caller.service())


async def _rooms(caller: Caller, _: str) -> Any:
    managers = await managers_of(caller.websocket, caller.user)
    return await rooms(caller.service(), managers)


async def _drives(caller: Caller, session_id: str) -> Any:
    return await drive_rows(
        caller.service(), session_id, caller.principal, include_terminal=True
    )


async def _drive(caller: Caller, address: str) -> Any:
    """What the view of one Drive shows."""
    names = _parts(address, 2)
    if names is None:
        return None
    session_id, drive_id = names
    service = caller.service()
    return [
        await read(session_id, drive_id, service, caller.principal)
        for read in (get_drive, list_deliveries, list_progress, list_audit)
    ]


async def _guests(caller: Caller, session_id: str) -> Any:
    listed = await guests_of(
        session_id, caller.websocket, caller.service(), caller.user
    )
    for guest in listed["guests"]:
        # Told in minutes; one that listens is heard of all the time.
        guest["last_seen"] = (guest.get("last_seen") or 0) // 60
    return listed


async def _metrics(caller: Caller, _: str) -> Any:
    snapshot = await read_metrics(caller.service())
    return {key: value for key, value in snapshot.items() if key != "uptime_s"}


async def _projects(caller: Caller, _: str) -> Any:
    listed = await project_rows(
        caller.service(), caller.folders, caller.user_id, include_hidden=True
    )
    for row in (*listed["projects"], listed["unassigned"]):
        # Moves on with every turn; ``saved_sessions`` tells of those.
        row.pop("last_active", None)
    caller.shown.folders["projects"] = {
        row["path"] for row in listed["projects"] if row["exists"] is not None
    }
    return listed


async def _saved_sessions(caller: Caller, _: str) -> Any:
    folders = caller.folders
    return await run_in_io_executor(lambda: folders.index(ready=False).shown_stamp())


async def _converting(caller: Caller, _: str) -> Any:
    """Which sessions are being converted; how far each is, the page asks by itself."""
    rows = await run_in_io_executor(converting_rows, caller.folders)
    return sorted(row["name"] for row in rows)


async def _pearls(caller: Caller, _: str) -> Any:
    return await pearls_mark(caller.folders, caller.service())


async def _given(caller: Caller, _: str) -> Any:
    if caller.user_id is None:
        return []
    return await run_in_io_executor(given_to, caller.user_id)


async def _session_marks(caller: Caller, _: str) -> Any:
    marks = await run_in_io_executor(session_marks, caller.user_id)
    return marks.to_public()


async def _node(caller: Caller, _: str) -> Any:
    socket, user = caller.websocket, caller.user
    operates = is_operator(socket, user)
    return await shown_state(get_node(socket, user), socket.app, operates)


async def _remote_access(caller: Caller, _: str) -> Any:
    """Counts what the switch for other devices shows."""
    return _THIS_RUN, caller.websocket.app.state.remote_access.version


async def _ssh_servers(caller: Caller, _: str) -> Any:
    """Counts what is told of the servers that are machines by SSH."""
    return _THIS_RUN, caller.websocket.app.state.ssh_servers.version


async def _nodes(caller: Caller, _: str) -> Any:
    return await node_rows(nodes_service(caller.websocket, caller.service()))


async def _gems(caller: Caller, _: str) -> Any:
    return await (await get_gems(caller.websocket, caller.user)).ask("list")


async def _book(caller: Caller, _: str) -> Any:
    """What all Gems of the account know of the user."""
    return await (await get_gems(caller.websocket, caller.user)).ask("book")


async def _gem(caller: Caller, gem_id: str) -> Any:
    """What the page of one Gem shows."""
    gems = await get_gems(caller.websocket, caller.user)
    return [
        await gems.ask("show", gem_id=gem_id),
        await gems.ask("diary", gem_id=gem_id, limit=_DIARY, before=None),
        await gems.ask("work", gem_id=gem_id),
        await gems.ask("results", gem_id=gem_id, limit=_LINES),
    ]


async def _symbionts(caller: Caller, _: str) -> Any:
    rows = await symbiont_rows(caller.websocket, caller.user)
    for row in rows["symbionts"]:
        # Told in minutes; one that listens is heard of all the time.
        row["last_seen"] //= 60
    return rows


async def _symbiont(caller: Caller, symbiont_id: str) -> Any:
    """What the page of one Symbiont shows besides its row."""
    symbionts = await get_symbionts(caller.websocket, caller.user)
    return [
        await symbionts.ask(
            "timeline", symbiont_id=symbiont_id, limit=_LINES, before=None
        ),
        await symbionts.ask("work", symbiont_id=symbiont_id),
    ]


async def _joining(caller: Caller, _: str) -> Any:
    """Whether and where machines may join, and the names of those that are kept out."""
    host = getattr(caller.service(), "host", None)
    kept_out = sorted(host.blocked_clients()) if host is not None else []
    return caller.websocket.app.state.joining.overview(), kept_out


async def _prefs(caller: Caller, _: str) -> Any:
    """What was set for every browser of the user; not what one of them chose."""
    prefs = await run_in_io_executor(load_prefs, caller.user_id)
    return set_everywhere(prefs)


async def _accounts(caller: Caller, _: str) -> Any:
    return await run_in_io_executor(accounts_mark, caller.websocket, caller.user)


async def _audit(caller: Caller, _: str) -> Any:
    """What the audit page shows, also of the creatures that run."""
    config = get_auth_config(caller.websocket)
    return await audit_of(caller.websocket.app.state, config, caller.service())


async def _settings(caller: Caller, _: str) -> Any:
    return await run_in_io_executor(settings_stamp, *choice_files(caller))


async def _packages(caller: Caller, _: str) -> Any:
    def read() -> tuple:
        return packages_fingerprint(), newer_stamp(), times_forgotten()

    return await run_in_io_executor(read)


async def _returns(caller: Caller, _: str) -> Any:
    return failed_on_workers(caller.service())


def _parts(address: str, count: int) -> list[str] | None:
    """The ``count`` names in ``address``, each encoded like in a URL."""
    names = [unquote(part) for part in address.split("/")]
    return names if len(names) == count else None


async def _pearl(caller: Caller, address: str) -> Any:
    names = _parts(address, 3)
    if names is None:
        return None
    path = await asyncio.to_thread(caller.folders.exact, names[0])
    return await stamp_of(caller.service(), path, *names[1:])


@dataclass(frozen=True)
class Kind:
    """How to read one kind of list, every how many beats, and whether it names one thing.

    With ``news`` it is also read when a session began, ended or changed members,
    with ``turns`` when a turn of any session began, asks, goes on or ended, with ``set``
    when a request that changes something is done. ``of`` is what it is made of: a beat
    reads it only when one of these has moved. ``by_time`` says that what it lists also
    changes with the time, so that it is read on every beat unless it is empty.
    """

    read: Callable[[Caller, str], Awaitable[Any]]
    beats: int = 1
    of_one: bool = False
    news: bool = False
    turns: bool = False
    set: bool = False
    of: tuple[str, ...] = ()
    by_time: bool = False


KINDS: dict[str, Kind] = {
    "runtime_graph": Kind(_runtime_graph, news=True, of=(RUNS,)),
    "active_sessions": Kind(_active_sessions, news=True, of=(RUNS,)),
    "open_sessions": Kind(
        _open_sessions,
        news=True,
        turns=True,
        of=(RUNS, SAVED, PROJECTS, FOLDERS, BROKEN_OFF),
    ),
    "session": Kind(
        _session, of_one=True, news=True, turns=True, set=True, of=(RUNS, SAVED)
    ),
    # Of one creature: ``modules:<session>/<creature>`` and so on.
    "modules": Kind(_modules, SELDOM, of_one=True, turns=True, set=True),
    "triggers": Kind(_triggers, SELDOM, of_one=True, turns=True, set=True),
    "memory": Kind(_memory, SELDOM, of_one=True, turns=True, set=True),
    # The messages and answers that wait at the server for a machine that is away.
    "held": Kind(_held, turns=True, of=(RUNS,)),
    # The last message, and what is new and decided, of every room of a running session.
    "rooms": Kind(_rooms, news=True, turns=True, of=(RUNS,)),
    # ``pearl:<session>/<creature>/<pearl>``, each part encoded like in a URL.
    "pearl": Kind(_pearl, of_one=True, news=True, turns=True, of=(RUNS, SAVED)),
    "drives": Kind(_drives, beats=2, of_one=True, of=(RUNS,)),
    # ``drive:<session>/<drive>``.
    "drive": Kind(_drive, beats=2, of_one=True, turns=True, of=(RUNS,)),
    "guests": Kind(_guests, of_one=True, news=True, of=(RUNS, LINKS), by_time=True),
    "metrics": Kind(_metrics, beats=2),
    "projects": Kind(
        _projects,
        beats=2,
        news=True,
        set=True,
        of=(RUNS, SAVED, PROJECTS, FOLDERS),
    ),
    "saved_sessions": Kind(_saved_sessions, news=True, of=(SAVED,)),
    "converting": Kind(_converting),
    "session_marks": Kind(_session_marks, of=(PROJECTS,)),
    # The newest version of every pearl of all saved sessions.
    "pearls": Kind(_pearls),
    # What other accounts gave the user.
    "given": Kind(_given),
    "nodes": Kind(_nodes, beats=4),
    "gems": Kind(_gems, beats=2, news=True, turns=True, of=(RUNS,), by_time=True),
    "book": Kind(_book, beats=2, turns=True, set=True),
    "gem": Kind(_gem, of_one=True, turns=True),
    "symbionts": Kind(_symbionts, beats=2, turns=True, of=(RUNS, LINKS), by_time=True),
    "symbiont": Kind(_symbiont, of_one=True),
    "remote_access": Kind(_remote_access),
    "joining": Kind(_joining, set=True),
    "ssh_servers": Kind(_ssh_servers),
    "node": Kind(_node, news=True, of=(PROCESS,)),
    "returns": Kind(_returns, news=True, of=(RUNS,)),
    "prefs": Kind(_prefs, beats=2, set=True, of=(PREFS,)),
    # Accounts, invitations, and the logins of the user.
    "accounts": Kind(_accounts, SELDOM, set=True),
    "audit": Kind(_audit, SELDOM, news=True, turns=True, set=True),
    "settings": Kind(_settings, beats=2, set=True, of=(SETTINGS,)),
    "packages": Kind(_packages, beats=2, set=True, of=(PACKAGES,)),
}


def _split(name: str) -> tuple[Kind, str] | None:
    """The kind and the id ``name`` stands for, or None when it names neither."""
    base, colon, one = name.partition(":")
    kind = KINDS.get(base)
    if kind is None:
        return None
    valid = bool(one) if kind.of_one else not colon
    return (kind, one) if valid else None


def _wanted(message: Any) -> list[str]:
    """The kinds a client message asks for that this server knows, in order."""
    names = message.get("watch") if isinstance(message, dict) else None
    if not isinstance(names, list):
        return []
    known = [
        name
        for name in dict.fromkeys(n for n in names if isinstance(n, str))
        if len(name) <= _MAX_KIND_LENGTH and _split(name) is not None
    ]
    return known[:MAX_KINDS]


def _is_small(content: Any) -> bool:
    """Whether a digest of ``content`` takes less than having a thread make it."""
    values = content.values() if isinstance(content, dict) else content
    return not isinstance(values, Collection) or (
        len(values) <= _FEW and not any(isinstance(v, (dict, list)) for v in values)
    )


def _digest(value: Any) -> str:
    text = json.dumps(value, sort_keys=True, default=str)
    return hashlib.blake2b(text.encode("utf-8", "replace"), digest_size=8).hexdigest()


async def _fingerprint(caller: Caller, name: str, look: Look) -> tuple[str, bool]:
    """A short stand-in for what the kind's route answers now, refusals included, and
    whether it stays that as long as nothing it is made of moves.

    A list that cannot be read never equals its last reading, so the page goes
    back to asking the route on every beat.
    """
    kind, one = _split(name)
    try:
        with one_look(look):
            content = await kind.read(caller, one)
        if _is_small(content):
            digest = _digest(content)
        else:
            digest = await run_in_io_executor(_digest, content)
        return digest, not kind.by_time or is_empty(content)
    except HTTPException as exc:
        return f"status:{exc.status_code}", False
    except Exception as exc:
        if isinstance(exc, KTError) and kt_error_status(exc) < 500:
            return f"status:{kt_error_status(exc)}", False
        logger.debug("Change check failed", kind=name, error=str(exc))
        return f"unread:{uuid.uuid4().hex}", False


@dataclass(frozen=True)
class Found:
    """What a reading of a kind found: its fingerprint, and what the kind was made of
    then, see :class:`Marks`. That is None unless the fingerprint surely stands for it,
    and the next beat reads again. From ``again_at`` on it is read again anyway."""

    stamp: str
    made_of: tuple[Any, ...] | None
    again_at: float = math.inf


class Watch:
    """The kinds one socket watches: their last reading and the readings under way.

    ``tell_news`` is called when kinds are to be read before their beat by :meth:`look`.
    """

    def __init__(self, caller: Caller, tell_news: Callable[[], None]) -> None:
        self._caller = caller
        self._tell_news = tell_news
        self._news = SessionNews(
            lambda: self._hear(lambda kind: kind.news),
            lambda: self._hear(lambda kind: kind.turns),
        )
        # Kinds to read for news, and those whose reading for it is not taken yet.
        self._due: set[str] = set()
        self._awaited: set[str] = set()
        self._names: list[str] = []
        self._quiet = False
        self._seen: dict[str, Found] = {}
        # How often news came, of sessions, turns and requests.
        self._heard = 0
        self._reading: dict[str, asyncio.Task[Found]] = {}

    @property
    def kinds(self) -> list[str]:
        """The kinds whose changes are seen now."""
        return [name for name in self._names if name in self._seen]

    def told(self, kinds: list[str]) -> dict[str, Any]:
        """``kinds`` with their stamps, for a message."""
        stamps = {name: self._seen[name].stamp for name in kinds}
        return {"kinds": kinds, "stamps": stamps}

    def choose(self, names: list[str], *, quiet: bool = False) -> None:
        """Watch exactly ``names``; a kind that stays keeps its last reading.

        ``quiet``: they are read for news, and seldom without.
        """
        self._quiet = quiet
        for name in self._reading.keys() - set(names):
            self._reading.pop(name).cancel()
        self._names = names
        self._due &= set(names)
        self._awaited &= set(names)
        self._follow()
        self._seen = {name: self._seen[name] for name in self.kinds}
        self._read(name for name in names if name not in self._seen)

    def beat(self, count: int) -> None:
        """Read the kinds due on beat ``count``."""
        self._follow()
        if self._quiet and count % QUIET_BEATS:
            return
        due = (name for name in self._names if not count % _split(name)[0].beats)
        self._read(due, within=SHARED_SECONDS, all_=not count % SELDOM)

    def _those(self, which: Callable[[Kind], bool]) -> set[str]:
        return {name for name in self._names if which(_split(name)[0])}

    def _follow(self) -> None:
        """Hear of the sessions that the caller has now."""
        if not self._those(lambda kind: kind.news or kind.turns or kind.of):
            self._news.stop()
            return
        try:
            self._news.follow(self._caller.service())
        except Exception as exc:
            logger.debug("No news of sessions", error=str(exc))

    def hear_of_request(self) -> None:
        """A request that may have changed something is done."""
        self._hear(lambda kind: kind.set)

    def _hear(self, which: Callable[[Kind], bool]) -> None:
        self._heard += 1
        already = bool(self._due)
        self._due |= self._those(which)
        if self._due and not already:
            self._tell_news()

    def look(self) -> None:
        """Read the kinds there is news for; one that is being read comes later."""
        self._read(list(self._due))

    @property
    def has_news(self) -> bool:
        """Whether readings for news are still to be begun or taken."""
        return bool(self._due or self._awaited & self._reading.keys())

    def _read(
        self, names: Iterable[str], *, within: float = 0.0, all_: bool = True
    ) -> None:
        """Read ``names``, unless ``all_`` only those that may be other than before."""
        # The readings of one beat share one look at the settings files.
        names = [name for name in names if name not in self._reading]
        look = Look()
        sources = {source for name in names for source in _split(name)[0].of}
        marks = Marks(self._caller, self._heard, sources, look)
        shared = replace(self._caller, within=within)
        for name in names:
            caller, read = shared, all_
            if name in self._due:
                caller, read = self._caller, True
                self._due.discard(name)
                self._awaited.add(name)
            self._reading[name] = asyncio.create_task(
                self._find(caller, name, look, marks, read)
            )

    async def _find(
        self, caller: Caller, name: str, look: Look, marks: Marks, read: bool
    ) -> Found:
        """Read a kind; unless ``read`` the last finding stays while nothing it is made
        of has moved."""
        # Taken before the reading: what moves meanwhile is seen on the next beat.
        made_of = await marks.of(_split(name)[0].of)
        known = self._seen.get(name)
        if not read and made_of is not None and known is not None:
            if made_of == known.made_of and moment() < known.again_at:
                return known
        with reading() as this:
            stamp, stays = await _fingerprint(caller, name, look)
        # What was found earlier may lack what moved the marks.
        is_of_then = stays and this.as_of >= marks.made_at
        return Found(stamp, made_of if is_of_then else None, this.again_at)

    async def settle(self) -> tuple[bool, list[str]]:
        """Take the finished readings: whether a kind joined, and the kinds that changed."""
        if self._reading:
            await asyncio.wait(self._reading.values(), timeout=SETTLE_SECONDS)
        joined, changed = False, []
        for name in [name for name in self._names if name in self._reading]:
            if not self._reading[name].done():
                continue
            current = self._reading.pop(name).result()
            if name not in self._seen:
                joined = True
            elif current.stamp != self._seen[name].stamp:
                changed.append(name)
            self._seen[name] = current
            self._awaited.discard(name)
        return joined, changed


@router.websocket("/ws/changes")
async def changes(
    websocket: WebSocket,
    user: User | None = Depends(get_optional_user),
    folders: SessionFolders = Depends(get_session_folders),
    principal: tuple = Depends(drive_principal),
):
    """Tell the client which of the kinds it watches changed."""
    await accept_with_auth_echo(websocket)
    caller = Caller(websocket, user, folders, principal)
    messages: asyncio.Queue[Any] = asyncio.Queue()
    page = websocket.app.state.push.pages.join(
        caller.user_id, lambda number: messages.put_nowait(_WhereAreYou(number))
    )
    reader = asyncio.create_task(_read(websocket, messages, page))
    watch = Watch(caller, lambda: messages.put_nowait(_NEWS))
    on_change = websocket.app.state.asked.on_change
    on_change.append(watch.hear_of_request)
    try:
        await _run(websocket, watch, messages)
    except (WebSocketDisconnect, RuntimeError):
        # ``RuntimeError``: a send after the client left.
        pass
    finally:
        on_change.remove(watch.hear_of_request)
        reader.cancel()
        page.leave()
        watch.choose([])


async def _read(
    websocket: WebSocket, messages: asyncio.Queue[Any], page: OpenPage
) -> None:
    """Queue what the client wants to watch; ``None`` once it is gone."""
    try:
        while True:
            text = await websocket.receive_text()
            if not page.takes(text):
                messages.put_nowait(text)
    except (WebSocketDisconnect, RuntimeError, KeyError):
        # ``KeyError``: a binary frame, which this socket does not take.
        messages.put_nowait(None)


async def _run(
    websocket: WebSocket, watch: Watch, messages: asyncio.Queue[Any]
) -> None:
    """Answer watch requests and report changes, beat by beat, until the client leaves."""
    loop = asyncio.get_running_loop()
    count = 0
    next_beat = loop.time() + BEAT_SECONDS
    last_sent = loop.time()
    # When to read for news, and the earliest time for that.
    next_look = math.inf
    may_look = 0.0

    async def send(kind: str, **fields: Any) -> None:
        nonlocal last_sent
        await websocket.send_json({"type": kind, **fields})
        last_sent = loop.time()

    while True:
        try:
            wait = max(0.0, min(next_beat, next_look) - loop.time())
            message = await asyncio.wait_for(messages.get(), wait)
        except asyncio.TimeoutError:
            if loop.time() >= next_beat:
                count += 1
                next_beat = loop.time() + BEAT_SECONDS
                watch.beat(count)
            watch.look()
            joined, changed = await watch.settle()
            may_look = loop.time() + NEWS_SECONDS
            next_look = may_look if watch.has_news else math.inf
        else:
            if message is _NEWS:
                next_look = max(may_look, loop.time())
                continue
            if message is None:
                return
            if isinstance(message, _WhereAreYou):
                await send("here", ask=message.number)
                continue
            asked = _parse(message)
            quiet = isinstance(asked, dict) and asked.get("quiet") is True
            watch.choose(_wanted(asked), quiet=quiet)
            _, changed = await watch.settle()
            joined = True
        if joined:
            await send("watching", **watch.told(watch.kinds), run=_THIS_RUN)
        if changed:
            await send("changed", **watch.told(changed))
        if loop.time() - last_sent >= ALIVE_SECONDS:
            await send("alive")


def _parse(text: str) -> Any:
    try:
        return json.loads(text)
    except ValueError:
        return None
