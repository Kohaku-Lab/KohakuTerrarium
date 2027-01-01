"""The servers that are machines by SSH, kept in ``<config>/ssh-machines.json``."""

from dataclasses import asdict, dataclass
from pathlib import Path

from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.atomic import read_json_to_change, write_json
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class Server:
    """One server. ``text`` is its login as the user typed it, ``folder`` another place for
    KT there than the usual one, and ``pairing`` the id under which it comes in, empty
    until it was here once. ``before`` is the one it had when it was removed here last: by
    it the server gets its name back, and with that its conversations."""

    id: str
    text: str
    name: str
    folder: str = ""
    account: int | None = None
    pairing: str = ""
    before: str = ""


class ServerFile:
    """Reads and writes the lists: the servers, and those that were removed; methods block
    for a moment."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or config_dir() / "ssh-machines.json"

    def read(self) -> tuple[list[Server], list[Server]]:
        """Both lists; what a broken file holds is kept beside it.

        Raises ``OSError`` when it cannot be read, so that it is not written over then.
        """
        said = read_json_to_change(self.path)
        if said is None:
            return [], []
        try:
            servers = [Server(**row) for row in said["servers"]]
            return servers, [Server(**row) for row in said.get("removed", ())]
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            logger.warning("the list of servers cannot be read", error=str(exc))
            return [], []

    def write(self, servers: list[Server], removed: list[Server]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        rows, gone = ([asdict(one) for one in kind] for kind in (servers, removed))
        write_json(self.path, {"version": 1, "servers": rows, "removed": gone})


__all__ = ["Server", "ServerFile"]
