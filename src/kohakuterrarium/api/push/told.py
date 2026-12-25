"""What the devices of an account were told, kept over a restart of KT."""

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from kohakuterrarium.api.push.items import Item
from kohakuterrarium.mcp_server.records import read_json, write_json
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class Known:
    """An item that was seen, ``since`` when, and what became of it.

    ``told`` are the devices that were sent it, ``seen`` those whose page was open in
    front. ``over``: nobody is told of it any more.
    """

    item: Item
    since: float
    told: list[str] = field(default_factory=list)
    seen: list[str] = field(default_factory=list)
    over: bool = False


class Told:
    """The file of one account. Methods read and write it and block."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._written: dict[str, Any] | None = None

    def load(self) -> tuple[dict[str, Known], dict[str, str]] | None:
        """What was known by id, and when each session was asked for something; None
        when nothing was kept."""
        try:
            content = read_json(self._path)
            known = {}
            for row in content["known"]:
                item = Item(**{**row["item"], "names": tuple(row["item"]["names"])})
                known[item.id] = Known(**{**row, "item": item})
            return known, dict(content["asked"])
        except FileNotFoundError:
            return None
        except (OSError, ValueError, KeyError, TypeError) as exc:
            logger.warning("What devices were told is not known", error=str(exc))
            return None

    def forget(self) -> None:
        self._path.unlink(missing_ok=True)
        self._written = None

    def save(self, known: dict[str, Known], asked: dict[str, str]) -> None:
        content = {"known": [asdict(one) for one in known.values()], "asked": asked}
        if content != self._written:
            write_json(self._path, content)
            self._written = content


__all__ = ["Known", "Told"]
