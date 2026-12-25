"""The way into the server of the desktop app, which opens only to programs of its user.

Requests go out as they are; the app's refusal is answered with a signature made with the
key file of this user (``api/auth/gates/program_pass.py`` is the server's side).
"""

from collections.abc import Generator
from urllib.parse import urlsplit

import httpx

from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.network.host_api import is_loopback
from kohakuterrarium.utils.network.remote_control_key import sign_join

JOIN_PATH = "/api/desktop/join"


class AppPass(httpx.Auth):
    """Joins the app at ``url`` when it asks for that; other servers never see it."""

    def __init__(self, url: str) -> None:
        parts = urlsplit(url)
        self._port = (parts.port or 80) if is_loopback(parts.hostname or "") else None
        # What also opens the app's sockets, once a request joined.
        self.headers: dict[str, str] = {}

    def auth_flow(
        self, request: httpx.Request
    ) -> Generator[httpx.Request, httpx.Response, None]:
        request.headers.update(self.headers)
        response = yield request
        refused = response.headers.get("x-auth-required") == "launch"
        if self._port is None or response.status_code != 401 or not refused:
            return
        signed = sign_join(config_path() / "remote-access", self._port)
        if signed is None:
            return
        at = request.url.copy_with(path=JOIN_PATH, query=None)
        # Only this answer is read whole: another one may be a stream.
        self.requires_response_body = True
        answer = yield httpx.Request("POST", at, headers={"X-KT-Join": signed})
        self.requires_response_body = False
        if not answer.is_success:
            return
        self.headers = {"X-KT-Program-Pass": answer.json()["pass"]}
        request.headers.update(self.headers)
        yield request


__all__ = ["AppPass"]
