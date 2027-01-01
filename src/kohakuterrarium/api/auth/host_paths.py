"""Keep ordinary users out of KohakuTerrarium's own files on the host.

With accounts on, a caller without the admin role or a valid admin token may not
name a path in the config folder: other users' folders, the shared sessions, the
account database, keys and tokens. :class:`HostPathMiddleware` checks every path a
request or socket frame carries. A limited account also reaches only its own folder
and the ones named for it; routes that use a path ask :class:`HostPaths` for that.
"""

import json
import os
import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import suppress
from functools import cached_property
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from fastapi import Depends, HTTPException
from starlette.concurrency import run_in_threadpool
from starlette.requests import HTTPConnection
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send
from starlette.websockets import WebSocketDisconnect

from kohakuterrarium.api.auth.accounts.first_admin import first_admin
from kohakuterrarium.api.auth.accounts.kinds import HOST, folders_on
from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.accounts.users import get_user_by_id
from kohakuterrarium.api.auth.db import auth_db_path, connection
from kohakuterrarium.api.auth.dependencies import (
    USER_SCOPE_KEY,
    asking_of,
    get_auth_config,
    get_optional_user,
    holds_admin_token,
)
from kohakuterrarium.api.auth.gates.link_paths import LINK_PATHS
from kohakuterrarium.api.auth.gates.socket_ticket import ticket_of
from kohakuterrarium.api.auth.nodes.open_sockets import open_sockets
from kohakuterrarium.modules.user_command.base import parse_slash_command
from kohakuterrarium.packages.locations import (
    ensure_local_project,
    packages_dir,
    project_dir,
)
from kohakuterrarium.terrarium.service.open_folders import (
    CallerPlaces,
    Judged,
    OpenFolders,
    closed_message,
)
from kohakuterrarium.utils.config_dir import config_dir, saved_sessions_dir
from kohakuterrarium.utils.file.path import coerce_fs_path
from kohakuterrarium.utils.file.scope import Access, FolderScope, Refusal, places
from kohakuterrarium.utils.limits import Limits

# Free text: a string under one of these keys is never used as a path.
PROSE_KEYS: frozenset[str] = frozenset(
    {
        "content",
        "data",
        "description",
        "message",
        "prompt",
        "purpose",
        "text",
        "title",
    }
)
# Free text a creature reads; a slash line there is a command with arguments.
_TYPED_KEYS = frozenset({"content", "message", "text"})
# The longest path Windows opens; other systems allow less.
_MAX_PATH_CHARS = 32767
# Keys whose value is a path even when it is a single name.
_PATH_KEY_RE = re.compile(r"path|pwd|cwd|dir|root")
_SCOPE_KEY = "kohakuterrarium.host_paths"
# Its body is the bytes of a file and names no path.
_UPLOAD_PATH = "/api/files/upload"
_TOKEN_FILE_VARS = ("KT_AUTH_HOST_TOKEN_FILE", "KT_AUTH_ADMIN_TOKEN_FILE")
_REFUSED_DETAIL = {
    "error": "host_path_refused",
    "message": "this path belongs to the host's own data",
}


def refusal_detail(
    refusal: str, folders: Iterable[str] = (), node: str = "_host"
) -> dict[str, Any]:
    """The answer to a refused path; ``folders`` are the ones to choose from."""
    if refusal == "private":
        return _REFUSED_DETAIL
    folders = list(folders)
    where = "this server" if node == "_host" else node
    return {
        "error": "folder_not_open",
        "code": "folder_not_open",
        "message": closed_message(folders, where),
        "node": node,
        "folders": folders,
    }


def _spellings(text: str) -> Iterator[Path]:
    """``text`` as a path: with ``~`` and ``file:`` understood, and taken literally."""
    for read in (coerce_fs_path, Path):
        try:
            yield read(text)
        except (OSError, RuntimeError, ValueError):
            continue


class HostPaths:
    """Which paths of the host one caller may name.

    Nobody but an operator (``everything``) may name KohakuTerrarium's own files,
    except installed packages, the local project, the default work folder and the
    caller's own folder. Every account has a project of its own, but the first
    administrator, who keeps the one the server had before. A ``limited`` caller works in a folder and a project of
    their own and in the ``named`` ones, and reads their saved sessions, installed
    packages, the server's local project and ``readable``; all else is closed.
    """

    def __init__(
        self,
        user_id: int | None = None,
        *,
        limited: bool = False,
        named: Iterable[str | Path] = (),
        readable: Iterable[str | Path] = (),
        everything: bool = False,
    ) -> None:
        self.everything = everything
        self.limited = limited and not everything
        self._user_id = user_id
        self._named = tuple(named)
        self._readable = tuple(readable)

    @staticmethod
    def _private_paths() -> list[Path]:
        database = auth_db_path()
        paths = [config_dir(), saved_sessions_dir(), database]
        paths += [database.with_name(database.name + s) for s in ("-wal", "-shm")]
        return paths + [
            Path(os.environ[name]) for name in _TOKEN_FILE_VARS if os.environ.get(name)
        ]

    @property
    def _own_folder(self) -> Path:
        if self._user_id is None:
            raise HTTPException(403, refusal_detail("outside"))
        return config_dir() / "users" / str(int(self._user_id))

    def own_work_folder(self) -> Path:
        """The folder a limited caller always has, created when it is missing."""
        folder = self._own_folder / "work"
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    @cached_property
    def has_own_project(self) -> bool:
        """Whether the caller's project is another one than the server's (blocking)."""
        if self._user_id is None:
            return False
        first = None if self.limited else first_admin()
        return first is None or first.id != self._user_id

    def own_project(self, *, create: bool = False) -> Path:
        """Where the caller keeps creatures of their own (blocking)."""
        own = self.has_own_project
        root = self._own_folder / "project" if own else project_dir()
        return ensure_local_project(root) if create else root

    def shown(self, path: str) -> str:
        """One of KohakuTerrarium's own files, for others than an operator by its name."""
        return path if self.everything else re.split(r"[\\/]", path)[-1]

    def places(self) -> CallerPlaces:
        """The caller's own folder, and all that is closed, for the node on this server."""
        own = [] if self._user_id is None else [str(self._own_folder)]
        return CallerPlaces(own=own, private=[str(p) for p in self._private_paths()])

    def _open_folders(self, named: Iterable[str | Path]) -> OpenFolders:
        own: tuple[Path, ...] = ()
        if self._user_id is not None:
            own = (self._own_folder / "work", self._own_folder / "project")
        return OpenFolders(tuple(map(str, named)), tuple(map(str, own)))

    def _to_read(self) -> list[str | Path]:
        own = [] if self._user_id is None else [self._own_folder]
        return [project_dir(), *self._readable, *own]

    @cached_property
    def scope(self) -> FolderScope:
        """The folders open to the caller."""
        if not self.limited:
            usable = [project_dir(), config_dir() / "work"]
            if self._user_id is not None:
                usable.append(self._own_folder)
            return FolderScope(
                own=usable,
                readable=[packages_dir()],
                private=self._private_paths(),
                everywhere=True,
            )
        return self._open_folders(self._named).scope(
            readable=self._to_read(), private=self._private_paths()
        )

    def open_folders(self) -> OpenFolders:
        """The folders a limited caller may work in, their own first."""
        return self._open_folders(self.scope.named)

    def judge(
        self, values: Sequence[str], access: Access = "write", base: str | None = None
    ) -> Judged:
        """Judge folders to work in, or configs to read, on this server."""
        if self._user_id is not None:
            self.own_work_folder()
        return self.open_folders().judge(
            values,
            access=access,
            base=base,
            readable=self._to_read(),
            private=self._private_paths(),
        )

    def folders(self) -> list[Path]:
        """The folders a limited caller may choose."""
        return [Path(folder) for folder in self.judge([]).folders]

    def refusal(
        self, value: str | Path, access: Access = "read", *, base: Path | None = None
    ) -> Refusal:
        """Why the caller may not use ``value``; relative paths start at ``base``."""
        return "" if self.everything else self.scope.refusal(value, access, base=base)

    def answer(self, refusal: Refusal) -> dict[str, Any]:
        """The answer to a refused path."""
        folders = map(str, self.folders()) if refusal == "outside" else ()
        return refusal_detail(refusal, folders)

    def refuses(
        self, value: str | Path, access: Access = "read", *, base: Path | None = None
    ) -> bool:
        """Whether the caller may not use ``value``."""
        return bool(self.refusal(value, access, base=base))

    def check(self, value: str | Path, access: Access = "read") -> None:
        """Raise a 403 when the caller may not use ``value``."""
        refusal = self.refusal(value, access)
        if refusal:
            raise HTTPException(403, self.answer(refusal))

    def check_values(self, values: Any, *, base: Path | None = None) -> None:
        """Raise a 403 when a string inside ``values`` names a path that is not open."""
        refusal = self.names_refused_path(values, base=base, closed=True)
        if refusal:
            raise HTTPException(403, self.answer(refusal))

    def names_refused_path(
        self, values: Any, *, base: Path | None = None, closed: bool = False
    ) -> Refusal:
        """Why a string inside decoded JSON or YAML names a refused path, if one does.

        Without ``closed`` only private paths and ``file:`` URLs count: any other
        text may just look like a path, or name one of another machine.
        """
        if self.everything:
            return ""
        found = (
            self._text_refusal(key, form, base, closed)
            for key, text in _strings(values)
            for form in {text, text.strip().strip("\"'")}
        )
        return next((refusal for refusal in found if refusal), "")

    def refuses_url(self, url_path: str, raw_path: bytes = b"") -> bool:
        """Whether a part of a request's URL steps out of a folder or names a path.

        A part of ``raw_path``, the URL as it was sent, may hold slashes.
        """
        sent = raw_path.partition(b"?")[0].decode("latin-1").split("/")
        parts = [*url_path.split("/"), *map(unquote, sent)]
        return any(".." in part.split("\\") for part in parts) or (
            bool(self.names_refused_path({"": parts}))
        )

    def _text_refusal(
        self, key: str, text: str, base: Path | None, closed: bool
    ) -> Refusal:
        if not text or (text.startswith("data:") and ".." not in text):
            return ""
        closed = closed or text[:5].lower() == "file:"
        found: set[Refusal] = set()
        for path in set(_spellings(text)):
            if len(os.path.normpath(path)) > _MAX_PATH_CHARS:
                continue
            for start in {base, None}:
                refusals = self._path_refusals(key, path, start)
                counts = closed and (start == base or path.is_absolute())
                found |= refusals if counts else refusals & {"private"}
        return (
            "private" if "private" in found else "outside" if "outside" in found else ""
        )

    def _path_refusals(self, key: str, path: Path, start: Path | None) -> set[Refusal]:
        steps_out = ".." in path.parts
        surely_a_path = bool(path.drive or path.root) or steps_out
        if len(path.parts) < 2 and not (surely_a_path or _PATH_KEY_RE.search(key)):
            return set()
        found: set[Refusal] = set()
        for place in places(start / path if start else path):
            # Only a private path is refused without looking whether something is there.
            there = os.path.exists(place)
            refusal = self.scope.refusal_at(place) if there or surely_a_path else ""
            if there or refusal == "private":
                found.add(refusal)
        return found

    def prune(self, node: dict[str, Any]) -> dict[str, Any]:
        """Drop refused entries from a file tree or folder listing."""
        for key in ("children", "directories"):
            if not self.everything and node.get(key):
                node[key] = [
                    self.prune(entry)
                    for entry in node[key]
                    if not self.refuses(entry["path"])
                ]
        return node


def _strings(value: Any, key: str = "") -> Iterator[tuple[str, str]]:
    """Every string inside ``value`` that is not free text, with the key it is under.

    The arguments of a typed command count as one string under ``args``.
    """
    if isinstance(value, str):
        if key not in PROSE_KEYS:
            yield key, value
        elif key in _TYPED_KEYS and value.startswith("/"):
            yield "args", parse_slash_command(value)[1]
    elif isinstance(value, Mapping):
        for name, item in value.items():
            yield "", str(name)
            yield from _strings(item, str(name))
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _strings(item, key)


def user_paths(app: Any, user: User | None) -> HostPaths:
    """What a user of ``app`` who is no operator may name; ``None`` has no login."""
    if user is None or not user.limited:
        return HostPaths(user.id if user is not None else None)
    return HostPaths(
        user.id,
        limited=True,
        named=folders_on(user.folders, HOST),
        readable=getattr(app.state, "config_roots", ()),
    )


def creature_limits(app: Any, user_id: int | None) -> Limits:
    """The limits of the creatures of a limited account of ``app``."""

    def folders() -> FolderScope:
        with connection() as conn:
            user = get_user_by_id(conn, user_id) if user_id is not None else None
        return user_paths(app, user).scope if user is not None else FolderScope()

    return Limits(folders)


def caller_limits(
    conn_info: HTTPConnection,
    user: User | None = Depends(get_optional_user),
) -> Limits | None:
    """Dependency: the limits for code that runs for the caller, ``None`` without any."""
    if user is None or not get_host_paths(conn_info, user).limited:
        return None
    return creature_limits(conn_info.app, user.id)


def checked_paths(scope: Scope) -> HostPaths | None:
    """The :class:`HostPaths` the middleware found for a request, if it looked."""
    return scope.get(_SCOPE_KEY)


def host_paths_for(conn: HTTPConnection, user: User | None) -> HostPaths:
    """What the caller of ``conn`` may name; operators and account-less hosts all."""
    cfg = get_auth_config(conn)
    if (
        not cfg.multi_user_enabled
        or (user is not None and user.role == "admin")
        or holds_admin_token(conn)
    ):
        return HostPaths(user.id if user is not None else None, everything=True)
    return user_paths(conn.app, user)


def get_host_paths(
    conn_info: HTTPConnection, user: User | None = Depends(get_optional_user)
) -> HostPaths:
    """Dependency: the :class:`HostPaths` of the request's caller."""
    known = conn_info.scope.get(_SCOPE_KEY)
    return known if known is not None else host_paths_for(conn_info, user)


def require_unlimited(paths: HostPaths = Depends(get_host_paths)) -> None:
    """Dependency: 403 for a limited account, which has no terminal, logs or variables."""
    if paths.limited:
        raise HTTPException(
            403,
            detail={
                "error": "limited_account",
                "code": "limited_account",
                "message": (
                    "Your account is limited on this server and cannot use this. "
                    "An administrator can change that in the account list."
                ),
            },
        )


class HostPathMiddleware:
    """Refuse requests and socket frames that name a path the caller may not use."""

    def __init__(self, app: ASGIApp):
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] not in ("http", "websocket")
            or not scope.get("path", "").startswith(("/api/", "/ws/"))
            # Checked with the rights of the account behind the invitation or key.
            or scope["path"] in LINK_PATHS
        ):
            await self._app(scope, receive, send)
            return
        conn = HTTPConnection(scope)
        paths, user = HostPaths(everything=True), None
        if get_auth_config(conn).multi_user_enabled:
            paths = await run_in_threadpool(self._paths_of, conn)
            user = scope[USER_SCOPE_KEY]
        if scope["type"] == "websocket":
            ticket = ticket_of(scope)
            login = ticket.login if ticket else asking_of(conn).login
            user_id = user.id if user else None
            with open_sockets(conn.app).of(user_id, login) as socket:
                with suppress(WebSocketDisconnect):
                    await self._checked(conn, paths, *socket.wrap(receive, send))
            return
        await self._checked(conn, paths, receive, send)

    async def _checked(
        self, conn: HTTPConnection, paths: HostPaths, receive: Receive, send: Send
    ) -> None:
        """Pass a request on unless it names a path its caller may not use."""
        scope = conn.scope
        if paths.everything:
            await self._app(scope, receive, send)
            return
        if scope["type"] == "websocket":
            receive = _checked_frames(paths, receive, send)
            values: Any = _query(conn)
        else:
            body = b""
            if scope["path"] != _UPLOAD_PATH:
                body, receive = await _read_body(receive)
            values = [_query(conn), _decoded(body)]
        refusal = await run_in_threadpool(
            lambda: (
                "private"
                if paths.refuses_url(scope["path"], scope.get("raw_path") or b"")
                else paths.names_refused_path(values)
            )
        )
        if refusal:
            detail = paths.answer(refusal)
            await JSONResponse({"detail": detail}, 403)(scope, receive, send)
            return
        await self._app(scope, receive, send)

    @staticmethod
    def _paths_of(conn: HTTPConnection) -> HostPaths:
        user = get_optional_user(conn)
        conn.scope[USER_SCOPE_KEY] = user
        paths = conn.scope[_SCOPE_KEY] = host_paths_for(conn, user)
        return paths


def _query(conn: HTTPConnection) -> dict[str, list[str]]:
    return {key: conn.query_params.getlist(key) for key in conn.query_params}


def _decoded(body: bytes | str | None) -> Any:
    try:
        return json.loads(body) if body else None
    except ValueError:
        return None


async def _read_body(receive: Receive) -> tuple[bytes, Receive]:
    """The whole request body, and a ``receive`` that hands it on once more."""
    chunks: list[bytes] = []
    pending: Message | None = None
    while True:
        message = await receive()
        if message["type"] != "http.request":
            pending = message
            break
        chunks.append(message.get("body", b""))
        if not message.get("more_body"):
            break
    body = b"".join(chunks)
    replay = [{"type": "http.request", "body": body, "more_body": pending is not None}]
    replay += [pending] if pending else []

    async def replayed() -> Message:
        return replay.pop(0) if replay else await receive()

    return body, replayed


def _checked_frames(paths: HostPaths, receive: Receive, send: Send) -> Receive:
    """A ``receive`` that answers frames naming a refused path instead of passing them."""

    async def checked() -> Message:
        while True:
            message = await receive()
            if message["type"] != "websocket.receive":
                return message
            frame = _decoded(message.get("text") or message.get("bytes"))
            refusal = await run_in_threadpool(paths.names_refused_path, frame)
            if not refusal:
                return message
            detail = paths.answer(refusal)
            answer = {"type": "error", "content": detail["message"]}
            await send({"type": "websocket.send", "text": json.dumps(answer)})

    return checked


__all__ = [
    "PROSE_KEYS",
    "caller_limits",
    "HostPathMiddleware",
    "HostPaths",
    "get_host_paths",
    "host_paths_for",
    "refusal_detail",
    "require_unlimited",
    "user_paths",
]
