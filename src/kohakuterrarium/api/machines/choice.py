"""What the user chose about other machines, kept for the next start."""

import ipaddress
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from kohakuterrarium.mcp_server.records import read_json, write_json
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

HOME = "home"
HERE = "here"
DEFAULT_PORT = 8100

Place = Literal["home", "here"]


@dataclass(frozen=True)
class Choice:
    """Whether other machines may join, and where they do.

    ``address`` is one the user gave: an IP address, a name, or a ``ws://`` or
    ``wss://`` address in front of KT; empty for the one KT finds.
    """

    on: bool = False
    place: Place = HOME
    port: int = DEFAULT_PORT
    address: str = ""

    @property
    def is_url(self) -> bool:
        return "://" in self.address

    @property
    def ip(self) -> str:
        """The address if it is an IP address, else empty."""
        try:
            return str(ipaddress.ip_address(self.address.strip("[]")))
        except ValueError:
            return ""

    @property
    def makes_sense(self) -> bool:
        """Whether every value is one that can be used."""
        return (
            isinstance(self.on, bool)
            and self.place in (HOME, HERE)
            and type(self.port) is int
            and 0 < self.port < 65536
            and isinstance(self.address, str)
            and _is_address(self.address)
        )


# It is copied into a command: nothing in it means anything to a shell.
_IN_NAME = re.compile(r"[\w.-]+")
_IN_URL = re.compile(r"[\w.\-:/\[\]~%]+")


def _is_address(text: str) -> bool:
    if not text:
        return True
    if not _IN_URL.fullmatch(text):
        return False
    try:
        if "://" in text:
            url = urlsplit(text)
            # Reading the port raises for one that is no number.
            has_host = bool(url.hostname) and url.port != 0
            return has_host and url.scheme in ("ws", "wss")
        ipaddress.ip_address(text.strip("[]"))
        return True
    except ValueError:
        return "://" not in text and bool(_IN_NAME.fullmatch(text))


class ChoiceFile:
    """One :class:`Choice` in a small file. Methods block for a moment."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def read(self) -> Choice:
        """What was chosen last; the default without a file that makes sense."""
        try:
            kept = read_json(self._path)
            choice = Choice(**{key: kept[key] for key in asdict(Choice())})
        except FileNotFoundError:
            return Choice()
        except (OSError, ValueError, KeyError, TypeError) as exc:
            logger.warning("The choice about machines is unreadable", error=str(exc))
            return Choice()
        return choice if choice.makes_sense else Choice()

    def write(self, choice: Choice) -> None:
        write_json(self._path, asdict(choice))


__all__ = ["DEFAULT_PORT", "HERE", "HOME", "Choice", "ChoiceFile", "Place"]
