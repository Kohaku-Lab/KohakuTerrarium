"""The list of a manager: what it has taken on, thought of, and does again and again."""

from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.session.files import lasting_path
from kohakuterrarium.utils.file.atomic import read_json_to_change, write_json

OPEN_STATES = ("idea", "open", "waiting")
STATES = (*OPEN_STATES, "done", "dropped", "stopped_by_user")
SOURCES = ("gem", "symbiont", "user")


@dataclass
class WorkItem:
    """One entry; ``wake`` is a rule of a Gem's ``rhythm/times.py``."""

    id: str
    what: str
    source: str = "gem"
    state: str = "open"
    note: str = ""
    session_path: str = ""
    session: str = ""
    wake: dict[str, Any] | None = None
    # Times of ``wake`` up to here have been, or lie before the rule was given.
    woken_until: float = 0.0
    created: float = 0.0
    changed: float = 0.0
    changed_by: str = "gem"

    @property
    def is_open(self) -> bool:
        return self.state in OPEN_STATES

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class WorkList:
    """The entries of one manager and their file; every change is saved at once.

    Raises ``OSError`` when the file cannot be opened.
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        self._last = 0
        self._items: dict[str, WorkItem] = {}
        self._load()

    def __iter__(self):
        return iter(self._items.values())

    def __len__(self) -> int:
        return len(self._items)

    def open(self) -> list[WorkItem]:
        return [item for item in self if item.is_open]

    def get(self, item_id: str) -> WorkItem:
        item = self._items.get(item_id)
        if item is None:
            raise NotFoundError(f"The list has no entry {item_id!r}")
        return item

    def add(self, what: str, *, now: float, by: str, **values: Any) -> WorkItem:
        """A new entry; ``by`` is who wrote it down."""
        what = what.strip()
        if not what:
            raise InvalidRequestError("An entry needs words that say what it is")
        self._last += 1
        item = WorkItem(
            id=f"g{self._last}",
            what=what,
            source=by if by in SOURCES else "gem",
            created=now,
        )
        self._apply(item, values, now, by)
        self._items[item.id] = item
        self._save()
        return item

    def change(self, item_id: str, *, now: float, by: str, **values: Any) -> WorkItem:
        """Change the given fields of an entry."""
        item = self.get(item_id)
        self._apply(item, values, now, by)
        self._save()
        return item

    def woken(self, item_id: str, until: float) -> None:
        """Its times up to ``until`` belong to a wake that begins now."""
        self.get(item_id).woken_until = until
        self._save()

    def remove(self, item_id: str) -> None:
        self.get(item_id)
        del self._items[item_id]
        self._save()

    def forget_finished(self, before: float) -> None:
        """Drop entries that were finished before that time."""
        old = [i.id for i in self if not i.is_open and i.changed < before]
        for item_id in old:
            del self._items[item_id]
        if old:
            self._save()

    @staticmethod
    def _apply(item: WorkItem, values: dict[str, Any], now: float, by: str) -> None:
        state = values.get("state")
        if state is not None and state not in STATES:
            raise InvalidRequestError(f"{state!r} is not a state: {', '.join(STATES)}")
        if "what" in values and not str(values["what"]).strip():
            raise InvalidRequestError("An entry needs words that say what it is")
        for name, value in values.items():
            setattr(item, name, value)
        if "wake" in values:
            item.woken_until = now
        item.changed, item.changed_by = now, by

    def _load(self) -> None:
        saved = read_json_to_change(self._path)
        if not isinstance(saved, dict):
            return
        self._last = int(saved.get("last") or 0)
        known = {f.name for f in fields(WorkItem)}
        for entry in saved.get("items") or []:
            if not (isinstance(entry, dict) and entry.get("id") and entry.get("what")):
                continue
            item = WorkItem(**{k: v for k, v in entry.items() if k in known})
            item.session_path = lasting_path(item.session_path or "")
            self._items[item.id] = item

    def _save(self) -> None:
        items = [item.to_dict() for item in self]
        write_json(self._path, {"last": self._last, "items": items})


__all__ = ["OPEN_STATES", "STATES", "WorkItem", "WorkList"]
