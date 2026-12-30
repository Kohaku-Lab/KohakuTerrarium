"""The running KT server, asked about its servers with the key of the config folder."""

from typing import Any

import httpx

from kohakuterrarium.errors import KTError
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.network.host_api import ports
from kohakuterrarium.utils.network.remote_control_key import sign_request

_BASE = "/api/remote-access/ssh"
# Taking a server away waits until it has sent everything and its worker has ended.
_LONGEST = 300.0


class RefusedError(KTError):
    """The server did not do it; ``reason`` is what it said as data."""

    def __init__(self, reason: dict[str, Any]) -> None:
        super().__init__(reason.get("message") or "")
        self.reason = reason


class NoServerError(KTError):
    """No KT server of this config folder runs."""


class RunningKT:
    """The KT server of this config folder."""

    def __init__(self) -> None:
        self._client = self._found()

    def _found(self) -> httpx.Client:
        for port in ports():
            url = f"http://127.0.0.1:{port}"
            client = httpx.Client(base_url=url, timeout=_LONGEST, trust_env=False)
            try:
                if self._send(client, "GET", "").is_success:
                    return client
            except httpx.HTTPError:
                pass
            client.close()
        raise NoServerError("KT is not running")

    @staticmethod
    def _send(client: httpx.Client, method: str, path: str, body: Any = None):
        signed = sign_request(config_dir() / "remote-access", method, _BASE + path)
        return client.request(method, _BASE + path, json=body, headers=signed)

    def ask(self, method: str, path: str = "", body: Any = None) -> dict[str, Any]:
        """The answer of the server; raises :class:`RefusedError`."""
        answer = self._send(self._client, method, path, body)
        try:
            said = answer.json()
        except ValueError:
            said = {}
        if answer.is_success:
            return said
        detail = said.get("detail") if isinstance(said, dict) else None
        if not isinstance(detail, dict):
            detail = {"message": str(detail or f"HTTP {answer.status_code}")}
        raise RefusedError(detail)

    def servers(self) -> list[dict[str, Any]]:
        return self.ask("GET")["servers"]


__all__ = ["NoServerError", "RefusedError", "RunningKT"]
