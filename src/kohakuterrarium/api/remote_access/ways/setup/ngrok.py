"""Setting up ngrok: the key of the user's account, and an address of a paid plan."""

import re
from pathlib import Path

from kohakuterrarium.api.remote_access.ways.base import WayError
from kohakuterrarium.api.remote_access.ways.setup.base import WaySetup
from kohakuterrarium.api.remote_access.ways.setup.names import typed_host
from kohakuterrarium.mcp_server.records import read_json, write_json
from kohakuterrarium.serving.tunnel.ngrok.agent import save_config

_KEY = re.compile(r"[A-Za-z0-9_-]{20,200}")


class NgrokSetup(WaySetup):
    """Keeps the key in ngrok's own settings file for KT; never shows it again."""

    def __init__(self, folder: Path) -> None:
        super().__init__()
        self.config = folder / "agent.yml"
        self._record_file = folder / "address.json"

    def step(self) -> str | None:
        return None if self.config.is_file() else "key"

    def key(self) -> str:
        """The user's key; empty when there is none."""
        try:
            return read_json(self.config)["agent"]["authtoken"]
        except (OSError, ValueError, KeyError, TypeError):
            return ""

    def _record(self) -> dict[str, str]:
        try:
            record = read_json(self._record_file)
        except (OSError, ValueError):
            return {}
        return record if isinstance(record, dict) else {}

    def address(self) -> str | None:
        return self._record().get("address") or None

    def wanted_address(self) -> str:
        """The address the user named; empty for the one ngrok gave the account."""
        return self._record().get("wanted", "")

    def submit(self, values: dict[str, str]) -> None:
        if self.step() != "key":
            raise WayError("wrong_step")
        # The website shows the key inside a command; the key is the last word.
        key = (values.get("key", "").split() or [""])[-1]
        if not _KEY.fullmatch(key):
            raise WayError("key_invalid")
        name = values.get("name", "").strip()
        wanted = f"https://{typed_host(name)}" if name else ""
        write_json(self._record_file, {"wanted": wanted, "address": wanted})
        save_config(self.config, key)

    def opened(self, address: str) -> None:
        """Remember the address ngrok gave."""
        record = self._record()
        if record.get("address") != address:
            write_json(self._record_file, {**record, "address": address})

    def forget(self) -> None:
        self.config.unlink(missing_ok=True)
        self._record_file.unlink(missing_ok=True)


__all__ = ["NgrokSetup"]
