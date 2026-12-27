"""The places a user has saved, by the name they gave them."""

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import ConflictError, NotFoundError
from kohakuterrarium.hypha.errors import PlaceTextError
from kohakuterrarium.hypha.place import CALLED, Place, parse_place
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.file.atomic import read_json, read_json_to_change, write_json
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

MAX_NAME = 60


@dataclass(frozen=True)
class SavedPlace:
    """One place of the list ``Where it works``.

    ``for_accounts``: accounts that may not run commands on this computer may work there.
    ``made_here``: a container that KT made, which goes with its entry.
    """

    place: Place
    for_accounts: bool = False
    made_here: bool = False
    # The folder of the account a calling machine belongs to; not told to clients.
    account: str = ""

    def to_dict(self) -> dict[str, Any]:
        """The entry for clients and for the file."""
        return {
            "name": self.place.name,
            "text": self.place.text,
            "base": self.place.base,
            "kind": self.place.kind,
            "folder": self.place.folder,
            "for_accounts": self.for_accounts,
            "made_here": self.made_here,
        }


class SavedPlaces:
    """The list in one file; all of it blocks on the disk."""

    def __init__(self, file: Path | None = None) -> None:
        self._file = file or config_path() / "hypha" / "places.json"

    def all(self) -> list[SavedPlace]:
        """The saved places in the order they were added."""
        try:
            rows = read_json(self._file)
        except (OSError, ValueError):
            return []
        return _read(rows)

    def by_name(self) -> dict[str, Place]:
        """The places by name, as :func:`parse_place` takes them."""
        return {one.place.name: one.place for one in self.all()}

    def find(self, text: str) -> Place:
        """The place that ``text`` names, a saved one or any other."""
        return parse_place(text, self.by_name())

    def save(
        self, text: str, name: str, *, was: str = "", account: str = "", **facts: bool
    ) -> SavedPlace:
        """Add a place, or change the one that ``was`` called so. A machine that calls
        belongs to ``account``."""
        name = " ".join(name.split())[:MAX_NAME]
        if not name or any(sign in name for sign in "<>@") or name in (".", ".."):
            raise PlaceTextError("A place needs a name without < > and @")
        rows = self._rows()
        taken = {one.place.name for one in rows} - {was}
        if name in taken:
            raise ConflictError(f"There is a place {name!r} already")
        place = replace(parse_place(text), name=name)
        account = account if place.kind == CALLED else ""
        entry = SavedPlace(place, account=account, **facts)
        at = next((i for i, one in enumerate(rows) if one.place.name == was), None)
        if was and at is None:
            raise NotFoundError(f"There is no place {was!r}")
        if at is None:
            rows.append(entry)
        else:
            kept = {"made_here": rows[at].made_here}
            if rows[at].place.base == place.base:
                kept["account"] = rows[at].account
            rows[at] = replace(entry, **kept)
        self._write(rows)
        return entry

    def remove(self, name: str) -> SavedPlace:
        """Take a place off the list; nothing happens to the computer itself."""
        rows = self._rows()
        gone = next((one for one in rows if one.place.name == name), None)
        if gone is None:
            raise NotFoundError(f"There is no place {name!r}")
        self._write([one for one in rows if one is not gone])
        return gone

    def _rows(self) -> list[SavedPlace]:
        return _read(read_json_to_change(self._file) or [])

    def _write(self, rows: list[SavedPlace]) -> None:
        self._file.parent.mkdir(parents=True, exist_ok=True)
        rows = [{**one.to_dict(), "account": one.account} for one in rows]
        write_json(self._file, rows)


def _read(rows: Any) -> list[SavedPlace]:
    found = []
    for row in rows if isinstance(rows, list) else ():
        try:
            place = replace(parse_place(row["text"]), name=str(row["name"]))
            facts = {key: row.get(key) is True for key in ("for_accounts", "made_here")}
            account = str(row.get("account") or "")
            found.append(SavedPlace(place, account=account, **facts))
        except (KeyError, TypeError, ValueError) as error:
            logger.warning("A saved place cannot be read", error=str(error))
    return found


def placed_as(works_at: str | None, package_tools_here: bool | None) -> dict[str, Any]:
    """What a start says of the place, with the text of a saved one, as a worker does
    not know the names of this list; empty when it says nothing (blocking)."""
    given: dict[str, Any] = {}
    if works_at is not None:
        given["works_at"] = SavedPlaces().find(works_at).written if works_at else ""
    if package_tools_here is not None:
        given["package_tools_here"] = package_tools_here
    return given


def open_to_accounts(place: Place) -> bool:
    """Whether the administrator gave ``place`` to accounts without commands here."""
    return any(
        one.for_accounts and one.place.base == place.base for one in SavedPlaces().all()
    )


def not_open(place: Place) -> str:
    """What an account hears whose place is closed to it."""
    return (
        f"Your account may not work at {place.label}. The administrator can give it to "
        "accounts in the list of places"
    )


def opened_by(place: Place) -> SavedPlace | None:
    """The entry that gives the calling machine ``place`` to all accounts, if any."""
    entries = (one for one in SavedPlaces().all() if one.place.base == place.base)
    return next((one for one in entries if one.for_accounts), None)


def opened_by_others(account: str) -> frozenset[str]:
    """The names of calling machines that other accounts gave to all, which ``account``
    sees beside its own."""
    return frozenset(
        one.place.target
        for one in SavedPlaces().all()
        if one.for_accounts and one.place.kind == CALLED and one.account != account
    )


__all__ = [
    "SavedPlace",
    "SavedPlaces",
    "not_open",
    "open_to_accounts",
    "opened_by",
    "opened_by_others",
    "placed_as",
]
