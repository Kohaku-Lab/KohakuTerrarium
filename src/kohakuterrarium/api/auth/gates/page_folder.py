"""Keys with which the page of a file reads what lies beside it.

Such a page runs in a closed frame that has no login. Its key stands in the address of
everything it loads (``/api/files/beside/<key>/<name>``), so relative names in the page, its
styles and its scripts carry it along. A request with a key becomes a read of that file for
whoever asked for the key, with their login: it passes every check as if they had sent it, and
is refused once their login, device or page is. A key reads one folder and what is below it,
and the files elsewhere that its maker names for it. It ends with the page that uses it, which
sends an empty POST to ``/api/files/beside/<key>/``.
"""

import json
import re
import secrets
import time
from collections import OrderedDict
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlencode

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import HTMLResponse, JSONResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from kohakuterrarium.api.auth.gates.entrance_mark import device_of

READ_PATH = "/api/files/raw"
UNUSED_SECONDS = 24 * 3600
_MOST_KEYS = 1000
_MOST_MISSED = 50
_ADDRESS = re.compile(r"/api/files/beside/([\w-]{43})/(.*)", re.ASCII | re.DOTALL)
# What says who sends a request; the frame's own never counts.
_WHO = re.compile(r"cookie|authorization|origin|x-admin-token|x-kt-.+")
_FROM_WHERE = re.compile(r"referer|sec-fetch-.+")
_FRAMES = frozenset({"iframe", "frame"})
# A page that leads its frame to another file has KT show it instead.
_GO = """<!doctype html><script>parent.postMessage({{jsonrpc:"2.0",method:"kt/openFile",\
params:{{path:{name},left:true}}}},"*")</script>"""
_GO_HEADERS = {
    "Content-Security-Policy": "sandbox allow-scripts; default-src 'none'; "
    "script-src 'unsafe-inline'"
}


@dataclass
class PageFolder:
    """What one key reads: ``folder``, for the reader that ``reader`` names in a query of
    :data:`READ_PATH`. ``who`` holds the login headers of its maker, ``device`` their paired
    device. ``elsewhere`` has the names of files outside the folder, with their whole paths,
    ``missed`` those that could not be read, with the reason. ``views`` pages use the key.
    """

    folder: str
    reader: Mapping[str, str]
    who: list[tuple[bytes, bytes]]
    device: str
    views: int = 1
    used_at: float = 0.0
    elsewhere: dict[str, str] = field(default_factory=dict)
    missed: dict[str, str] = field(default_factory=dict)

    def note(self, name: str, reason: str) -> None:
        if name in self.missed or len(self.missed) < _MOST_MISSED:
            self.missed[name] = reason

    def reach(self, path: str) -> str:
        """The name below the key of the file ``path``, which lies anywhere."""
        for name, known in self.elsewhere.items():
            if known == path:
                return name
        last = re.split(r"[\\/]", path)[-1]
        name = f"~{secrets.token_hex(6)}/{last}"
        self.elsewhere[name] = path
        return name

    def request_for(self, name: str, scope: Scope) -> Scope:
        """The request ``scope`` as a read of the file ``name`` by the maker of the key."""
        asked = {**self.reader, "download": "true"}
        if name in self.elsewhere:
            asked["path"] = self.elsewhere[name]
        else:
            asked |= {"path": self.folder + name, "within": self.folder}
        own = [
            (key, value)
            for key, value in scope["headers"]
            if not _WHO.fullmatch(said := key.decode("latin-1").lower())
            and not _FROM_WHERE.fullmatch(said)
        ]
        return {
            **scope,
            "path": READ_PATH,
            "raw_path": READ_PATH.encode(),
            "query_string": urlencode(asked).encode(),
            "headers": [*own, *self.who],
        }


class PageFolders:
    """The keys of one application, in memory."""

    def __init__(self) -> None:
        self._folders: OrderedDict[str, PageFolder] = OrderedDict()

    def open(self, scope: Scope, folder: str, reader: Mapping[str, str]) -> str:
        """A key to ``folder`` for whoever sent the request ``scope``."""
        who = [
            (key, value)
            for key, value in scope["headers"]
            if _WHO.fullmatch(key.decode("latin-1").lower())
        ]
        key = secrets.token_urlsafe(32)
        self._folders[key] = PageFolder(folder, reader, who, _device_id(scope))
        self._folders[key].used_at = time.monotonic()
        while len(self._folders) > _MOST_KEYS:
            self._folders.popitem(last=False)
        return key

    def find(self, key: str) -> PageFolder | None:
        """What ``key`` reads; ``None`` for one that is unknown or was not used for a day."""
        found = self._folders.get(key)
        now = time.monotonic()
        if found is None or now - found.used_at > UNUSED_SECONDS:
            self._folders.pop(key, None)
            return None
        found.used_at = now
        self._folders.move_to_end(key)
        return found

    def leave(self, key: str) -> None:
        """One page less uses ``key``, which ends with the last of them."""
        found = self._folders.get(key)
        if found is not None:
            found.views -= 1
            if found.views <= 0:
                del self._folders[key]


def _device_id(scope: Scope) -> str:
    device = device_of(scope)
    return device.id if device is not None else ""


def _asked(scope: Scope, method: str) -> re.Match[str] | None:
    if scope["type"] != "http" or scope["method"] != method:
        return None
    return _ADDRESS.fullmatch(scope["path"])


def asked_beside(app: Any, scope: Scope) -> tuple[PageFolder | None, str] | None:
    """The folder and the name of the file that a request with a key asks ``app`` for;
    ``None`` for any other request."""
    folders = getattr(getattr(app, "state", None), "page_folders", None)
    if folders is None or not (match := _asked(scope, "GET")) or not match[2]:
        return None
    key, name = match.groups()
    steps = name.split("/")
    is_name = "\\" not in name and not {"", ".", ".."}.intersection(steps)
    return folders.find(key) if is_name else None, name


class PageFolderMiddleware:
    """Turns a request with a key into one of its maker, before the login checks."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        app = scope.get("app")
        if (left := _asked(scope, "POST")) and not left[2]:
            app.state.page_folders.leave(left[1])
            await Response(status_code=204)(scope, receive, send)
            return
        asked = asked_beside(app, scope)
        if asked is None:
            await self._app(scope, receive, send)
            return
        folder, name = asked
        if folder is None or folder.device != _device_id(scope):
            gone = {"detail": "This page has to be opened again.", "code": "failed"}
            answer = JSONResponse(gone, 404, {"Access-Control-Allow-Origin": "*"})
            await answer(scope, receive, send)
            return
        if Headers(scope=scope).get("sec-fetch-dest") in _FRAMES:
            text = json.dumps(name).replace("<", "\\u003c")
            await HTMLResponse(_GO.format(name=text), headers=_GO_HEADERS)(
                scope, receive, send
            )
            return
        sending = _ToFrame(send, folder, name)
        await self._app(folder.request_for(name, scope), receive, sending)


class _ToFrame:
    """Lets the frame, which has no address of its own, read the answer, and notes the
    reason of a refusal."""

    def __init__(self, send: Send, folder: PageFolder, name: str) -> None:
        self._send = send
        self._folder = folder
        self._name = name
        self._refused: bytes | None = None

    async def __call__(self, message: Message) -> None:
        if message["type"] == "http.response.start":
            headers = MutableHeaders(raw=list(message["headers"]))
            del headers["set-cookie"]
            headers["Access-Control-Allow-Origin"] = "*"
            headers["Timing-Allow-Origin"] = "*"
            headers["Cache-Control"] = "no-cache"
            message = {**message, "headers": headers.raw}
            if message["status"] >= 400 and message["status"] != 416:
                self._refused = b""
        elif self._refused is not None:
            self._refused += message.get("body", b"")
            if not message.get("more_body"):
                self._folder.note(self._name, _reason(self._refused))
        await self._send(message)


def _reason(body: bytes) -> str:
    try:
        said = json.loads(body)
    except ValueError:
        return "failed"
    said = said if isinstance(said, dict) else {}
    detail = said.get("detail")
    code = said.get("code") or (detail.get("error") if isinstance(detail, dict) else "")
    return code if isinstance(code, str) and code else "failed"


__all__ = [
    "PageFolder",
    "PageFolderMiddleware",
    "PageFolders",
    "asked_beside",
]
