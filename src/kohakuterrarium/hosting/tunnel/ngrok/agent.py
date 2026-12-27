"""The fixed address of an ngrok account."""

import json
import re
from pathlib import Path

from kohakuterrarium.hosting.records import write_json
from kohakuterrarium.hosting.tunnel.running import Reader, TunnelError

_ERROR = re.compile(r"ERR_NGROK_\d+")
_REPEATED_KEY = re.compile(r"(authtoken: )[^\s\\\"]+")
# The account refuses the key: not a key, revoked, or none sent.
_KEY_ERRORS = frozenset({"ERR_NGROK_105", "ERR_NGROK_107", "ERR_NGROK_4018"})
_SESSION = ("session established", "session started")
_LOST = (
    "starting reconnect loop",
    "failed to reconnect session",
    "heartbeat timeout, terminating session",
)


def ngrok_config(token: str) -> dict:
    """Settings for KT alone.

    ngrok's page on this computer stays off: it shows requests and opens tunnels for
    whoever asks. So does being managed from ngrok's website.
    """
    return {
        "version": 3,
        "agent": {
            "authtoken": token,
            "console_ui": False,
            "remote_management": False,
            "update_check": False,
            "web_addr": False,
        },
    }


def ngrok_command(program: str, port: int, config: Path, address: str) -> list[str]:
    """Lead the account's address, or ``address`` when one is named, to ``port``."""
    command = [program, "http", f"http://127.0.0.1:{port}", "--config", str(config)]
    command += ["--inspect=false", "--log=stderr", "--log-format=json"]
    return [*command, "--url", address] if address else command


def save_config(path: Path, token: str) -> None:
    """Write the settings, which hold the key, for this user only."""
    write_json(path, ngrok_config(token))


class NgrokReader(Reader):
    """Learns the address and connections from ngrok's log, which can repeat ``key``;
    that is empty when KT does not know it."""

    def __init__(self, key: str) -> None:
        super().__init__()
        self._key = key
        self._error = ""

    def without_secrets(self, line: str) -> str:
        line = line.replace(self._key, "...") if self._key else line
        return _REPEATED_KEY.sub(r"\1...", line)

    def _connected(self, line: str) -> bool | None:
        found = _ERROR.search(line)
        self._error = found.group() if found else self._error
        try:
            entry = json.loads(line)
        except ValueError:
            return None
        if not isinstance(entry, dict):
            return None
        message, url = str(entry.get("msg", "")), str(entry.get("url", ""))
        if message.startswith("started") and url.startswith("https://"):
            self.address = url.rstrip("/")
            return True
        if message.endswith(_LOST):
            return False
        return True if message.endswith(_SESSION) else None

    def problem(self) -> TunnelError:
        if self._error in _KEY_ERRORS:
            return TunnelError("key_refused", self._last_line, self._error)
        if self._error:
            return TunnelError("ngrok_refused", self._last_line, self._error)
        return super().problem()


__all__ = ["NgrokReader", "ngrok_command", "ngrok_config", "save_config"]
