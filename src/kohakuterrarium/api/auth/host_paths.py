"""Keep ordinary users out of KohakuTerrarium's own files on the host.

With accounts on, a caller without the admin role or a valid admin token may not
name a path in the config folder: other users' folders, the shared sessions, the
account database, keys and tokens. :class:`HostPathMiddleware` checks every path a
request or socket frame carries; routes that list, write, move or delete ask
:class:`HostPaths` themselves.
"""

import json
import os
import re
from collections.abc import Iterable, Iterator, Mapping
from functools import cached_property
from pathlib import Path
from typing import Any, Literal

from fastapi import Depends, HTTPException
from starlette.concurrency import run_in_threadpool
from starlette.requests import HTTPConnection
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from kohakuterrarium.api.auth.db import auth_db_path
from kohakuterrarium.api.auth.dependencies import (
    USER_SCOPE_KEY,
    get_auth_config,
    get_optional_user,
    holds_admin_token,
)
from kohakuterrarium.api.auth.models import User
from kohakuterrarium.modules.user_command.base import parse_slash_command
from kohakuterrarium.packages.locations import packages_dir, project_dir
from kohakuterrarium.studio.persistence.store import _session_dir
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.path import coerce_fs_path

Access = Literal["read", "write", "whole"]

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


def _identity(path: Path) -> tuple[int, int] | None:
    """The device and file number, the same under every spelling of a path."""
    try:
        stat = path.stat()
    except (OSError, ValueError):
        return None
    return (stat.st_dev, stat.st_ino) if stat.st_ino else None


def _marks(paths: Iterable[Path]) -> set[object]:
    """What :func:`_is_marked` recognises ``paths`` by: identity and spelling."""
    found: set[object] = set()
    for path in paths:
        resolved = path.expanduser().resolve()
        found.add(os.path.normcase(resolved))
        found.add(_identity(resolved))
    return found - {None}


def _is_marked(path: Path, marks: set[object]) -> bool:
    return os.path.normcase(path) in marks or _identity(path) in marks


def _spellings(text: str) -> Iterator[Path]:
    """``text`` as a path: with ``~`` and ``file:`` understood, and taken literally."""
    for read in (coerce_fs_path, Path):
        try:
            yield read(text)
        except (OSError, RuntimeError, ValueError):
            continue


def _places(path: Path) -> Iterator[Path]:
    """Where ``path`` leads: ``..`` followed on disk, and ``..`` taken out of the text."""
    for spelled in {path, Path(os.path.normpath(path))}:
        try:
            yield spelled.resolve()
        except (OSError, RuntimeError, ValueError):
            continue


class HostPaths:
    """Which paths of the host one caller may name.

    ``whole`` access moves or deletes a path with everything below it. Installed
    packages may be read, and the local project and the default work folder used,
    although they are inside the config folder.
    """

    def __init__(self, user_id: int | None = None, *, everything: bool = False) -> None:
        self.everything = everything
        self._user_id = user_id

    @cached_property
    def _private_paths(self) -> list[Path]:
        database = auth_db_path()
        paths = [config_dir(), Path(_session_dir()), database]
        paths += [database.with_name(database.name + s) for s in ("-wal", "-shm")]
        return paths + [
            Path(os.environ[name]) for name in _TOKEN_FILE_VARS if os.environ.get(name)
        ]

    @cached_property
    def _private(self) -> set[object]:
        return _marks(self._private_paths)

    @cached_property
    def _usable(self) -> set[object]:
        usable = [project_dir(), config_dir() / "work"]
        if self._user_id is not None:
            usable.append(config_dir() / "users" / str(int(self._user_id)))
        return _marks(usable)

    @cached_property
    def _readable(self) -> set[object]:
        return _marks([packages_dir()])

    @cached_property
    def _above(self) -> set[object]:
        """Every folder that holds something private."""
        resolved = [path.expanduser().resolve() for path in self._private_paths]
        return _marks({parent for path in resolved for parent in path.parents})

    def refuses(
        self, value: str | Path, access: Access = "read", *, base: Path | None = None
    ) -> bool:
        """Whether the caller may not use ``value``; relative paths start at ``base``."""
        if self.everything:
            return False
        try:
            path = coerce_fs_path(value)
        except (OSError, RuntimeError, ValueError):
            return False  # Not a path this host can open.
        full = base / path if base else path
        return any(self._refuses(place, access) for place in _places(full))

    def _refuses(self, path: Path, access: Access) -> bool:
        for node in (path, *path.parents):
            if _is_marked(node, self._usable):
                return False
            if _is_marked(node, self._readable):
                return access != "read"
            if _is_marked(node, self._private):
                return True
        return access == "whole" and _is_marked(path, self._above)

    def check(self, value: str | Path, access: Access = "read") -> None:
        """Raise a 403 when the caller may not use ``value``."""
        if self.refuses(value, access):
            raise HTTPException(403, _REFUSED_DETAIL)

    def check_values(self, values: Any, *, base: Path | None = None) -> None:
        """Raise a 403 when a string inside ``values`` names a refused path."""
        if self.names_refused_path(values, base=base):
            raise HTTPException(403, _REFUSED_DETAIL)

    def names_refused_path(self, values: Any, *, base: Path | None = None) -> bool:
        """Whether any string inside decoded JSON or YAML names a refused path."""
        return not self.everything and any(
            self._text_refused(key, form, base)
            for key, text in _strings(values)
            for form in {text, text.strip().strip("\"'")}
        )

    def refuses_url(self, url_path: str) -> bool:
        """Whether a part of a request's URL steps out of a folder or names a path."""
        parts = url_path.split("/")
        return any(".." in part.split("\\") for part in parts) or (
            self.names_refused_path({"": parts})
        )

    def _text_refused(self, key: str, text: str, base: Path | None) -> bool:
        if not text or (text.startswith("data:") and ".." not in text):
            return False
        return any(
            self._path_refused(key, path, start)
            for path in set(_spellings(text))
            if len(os.path.normpath(path)) <= _MAX_PATH_CHARS
            for start in {base, None}
        )

    def _path_refused(self, key: str, path: Path, start: Path | None) -> bool:
        steps_out = ".." in path.parts
        surely_a_path = bool(path.drive or path.root) or steps_out
        if len(path.parts) < 2 and not (surely_a_path or _PATH_KEY_RE.search(key)):
            return False
        # Any other relative name is a path only when something is there.
        return any(
            (surely_a_path or os.path.exists(place)) and self._refuses(place, "read")
            for place in _places(start / path if start else path)
        )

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


def host_paths_for(conn: HTTPConnection, user: User | None) -> HostPaths:
    """What the caller of ``conn`` may name; operators and account-less hosts all."""
    cfg = get_auth_config(conn)
    if (
        not cfg.multi_user_enabled
        or (user is not None and user.role == "admin")
        or holds_admin_token(conn)
    ):
        return HostPaths(everything=True)
    return HostPaths(user.id if user is not None else None)


def get_host_paths(
    conn_info: HTTPConnection, user: User | None = Depends(get_optional_user)
) -> HostPaths:
    """Dependency: the :class:`HostPaths` of the request's caller."""
    known = conn_info.scope.get(_SCOPE_KEY)
    return known if known is not None else host_paths_for(conn_info, user)


class HostPathMiddleware:
    """Refuse requests and socket frames that name a path the caller may not use."""

    def __init__(self, app: ASGIApp):
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] not in ("http", "websocket")
            or not scope.get("path", "").startswith(("/api/", "/ws/"))
            or not get_auth_config(HTTPConnection(scope)).multi_user_enabled
        ):
            await self._app(scope, receive, send)
            return
        conn = HTTPConnection(scope)
        paths = await run_in_threadpool(self._paths_of, conn)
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
        if await run_in_threadpool(
            lambda: paths.refuses_url(scope["path"]) or paths.names_refused_path(values)
        ):
            await JSONResponse({"detail": _REFUSED_DETAIL}, 403)(scope, receive, send)
            return
        await self._app(scope, receive, send)

    @staticmethod
    def _paths_of(conn: HTTPConnection) -> HostPaths:
        user = get_optional_user(conn, conn.headers.get("authorization"))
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
            if not await run_in_threadpool(paths.names_refused_path, frame):
                return message
            answer = {"type": "error", "content": _REFUSED_DETAIL["message"]}
            await send({"type": "websocket.send", "text": json.dumps(answer)})

    return checked


__all__ = [
    "PROSE_KEYS",
    "HostPathMiddleware",
    "HostPaths",
    "get_host_paths",
    "host_paths_for",
]
