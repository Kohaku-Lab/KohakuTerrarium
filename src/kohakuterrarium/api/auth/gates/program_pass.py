"""Let programs of this user, such as the VS Code extension, into the desktop app's server.

A program that can read the key file of this user signs one request with it and gets a
pass, which then stands in for the cookie of the app's window. It signs for one server:
the port is part of what is signed. The pass is kept in memory and ends with the server.
Host tokens and accounts are checked after it as ever.
"""

import hashlib
import hmac
import re
import secrets
import time
from pathlib import Path

from starlette.datastructures import Headers
from starlette.requests import HTTPConnection
from starlette.types import Scope

from kohakuterrarium.api.auth.gates.caller import is_at_the_computer
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.network.remote_control_key import make_key, read_key

logger = get_logger(__name__)

JOIN_PATH = "/api/desktop/join"
# "<unix seconds>.<nonce>.<hex HMAC-SHA256 of 'kt-join <port> <seconds> <nonce>'>"
JOIN_HEADER = "x-kt-join"
PASS_HEADER = "x-kt-program-pass"
VALID_SECONDS = 30
_SIGNED = re.compile(r"(\d{1,11})\.([\w-]{16,64})\.([0-9a-f]{64})", re.ASCII)


class ProgramPasses:
    """Hold the pass of one server and give it for a signature with the key in ``folder``."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder
        self._pass = secrets.token_urlsafe(32)
        # Signatures that were used, with the time from which they are too old anyway.
        self._used: dict[str, float] = {}
        try:
            make_key(folder)
        except OSError as exc:
            logger.warning("No other program can join this server", error=str(exc))

    def join(self, scope: Scope) -> str | None:
        """The pass, for a request that was signed for this server just now and once."""
        if not is_at_the_computer(HTTPConnection(scope)):
            return None
        match = _SIGNED.fullmatch(Headers(scope=scope).get(JOIN_HEADER, ""))
        key = read_key(self._folder)
        if match is None or key is None:
            return None
        at, nonce, signature = match.groups()
        now = time.time()
        text = f"kt-join {scope['server'][1]} {at} {nonce}"
        expected = hmac.new(key.encode(), text.encode(), hashlib.sha256).hexdigest()
        if abs(now - int(at)) > VALID_SECONDS or not hmac.compare_digest(
            signature, expected
        ):
            return None
        self._used = {one: end for one, end in self._used.items() if end >= now}
        if signature in self._used:
            return None
        self._used[signature] = int(at) + VALID_SECONDS
        return self._pass

    def accepts(self, scope: Scope) -> bool:
        """Whether a request brings the pass."""
        given = Headers(scope=scope).get(PASS_HEADER, "")
        return (
            bool(given)
            and secrets.compare_digest(given.encode("utf-8"), self._pass.encode())
            and is_at_the_computer(HTTPConnection(scope))
        )


__all__ = ["JOIN_HEADER", "JOIN_PATH", "PASS_HEADER", "VALID_SECONDS", "ProgramPasses"]
