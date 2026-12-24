"""Setting up OpenAI's tunnel: its ID, the user's key, and where the program lies."""

import re
import secrets
from pathlib import Path

from kohakuterrarium.api.remote_access.ways.base import WayError
from kohakuterrarium.api.remote_access.ways.setup.base import WaySetup
from kohakuterrarium.mcp_server.records import read_json, write_json
from kohakuterrarium.serving.tunnel.openai.client import TUNNEL_ID
from kohakuterrarium.utils.file.private import write_private_text

_KEY = re.compile(r"[!-~]{20,1000}")


class OpenAISetup(WaySetup):
    """Keeps the key in a file for ``tunnel-client``; never shows it again."""

    def __init__(self, folder: Path) -> None:
        super().__init__()
        self.key_file = folder / "openai.key"
        self._record_file = folder / "tunnel.json"

    def _record(self) -> dict[str, str]:
        try:
            record = read_json(self._record_file)
            is_whole = TUNNEL_ID.fullmatch(record["tunnel_id"]) and record["secret"]
        except (OSError, ValueError, KeyError, TypeError):
            return {}
        return record if is_whole and self.key_file.is_file() else {}

    def step(self) -> str | None:
        return None if self._record() else "tunnel"

    def address(self) -> str | None:
        """The ID of the tunnel, which is what ChatGPT asks for."""
        return self._record().get("tunnel_id")

    def secret(self) -> str:
        """What the requests of this tunnel prove themselves with."""
        return self._record().get("secret", "")

    def program(self) -> str:
        """The program the user named; empty for the one on the PATH."""
        return self._record().get("program", "")

    def submit(self, values: dict[str, str]) -> None:
        if self.step() != "tunnel":
            raise WayError("wrong_step")
        tunnel_id = values.get("name", "").strip()
        if not TUNNEL_ID.fullmatch(tunnel_id):
            raise WayError("tunnel_id_invalid")
        key = values.get("key", "").strip()
        if not _KEY.fullmatch(key):
            raise WayError("openai_key_invalid")
        # Windows puts quotes around a copied path.
        program = values.get("program", "").strip().strip('"')
        if program and not (Path(program).is_absolute() and Path(program).is_file()):
            raise WayError("program_not_found")
        write_private_text(self.key_file, key)
        record = {"tunnel_id": tunnel_id, "program": program}
        write_json(self._record_file, {**record, "secret": secrets.token_urlsafe(32)})

    def forget(self) -> None:
        self._record_file.unlink(missing_ok=True)
        self.key_file.unlink(missing_ok=True)


__all__ = ["OpenAISetup"]
