"""How a host recognizes a machine whose worker comes with another name."""

import hashlib
import secrets
from pathlib import Path

from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.logging import get_logger

ID_FILE = "machine-id"
# Tells computers apart that share one settings folder over the network.
_SYSTEM_ID = Path("/etc/machine-id")

logger = get_logger(__name__)


def machine_id(home: Path | None = None) -> str:
    """The id of this machine, the same at every start; empty when it cannot be kept.

    ``home`` is the folder of a worker, by default that of this process.

    Requires blocking.
    """
    try:
        made = _kept_id((home or config_dir()) / ID_FILE)
    except OSError as exc:
        logger.warning("the id of this machine cannot be kept", error=str(exc))
        return ""
    try:
        system = _SYSTEM_ID.read_text(encoding="utf-8").strip()
    except OSError:
        system = ""
    if not made:
        return ""
    return hashlib.sha256(f"{made} {system}".encode()).hexdigest()[:32]


def _kept_id(path: Path) -> str:
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("x", encoding="utf-8") as file:
                file.write(secrets.token_hex(16))
        except FileExistsError:
            logger.debug("another worker made the id of this machine")
    return path.read_text(encoding="utf-8").strip()


__all__ = ["ID_FILE", "machine_id"]
