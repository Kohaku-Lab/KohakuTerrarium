"""Session state by name: the creature's notes and the entries code keeps."""

from collections.abc import Callable
from typing import Any

from kohakuterrarium.core.memory.model import (
    CODE,
    EARLIER,
    NoteChange,
    is_reserved_name,
)
from kohakuterrarium.core.memory.store import Notes
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Names older versions stored beside the notes, though code wrote them.
_CODE_NAMES = frozenset(
    {"skills.enabled", "pev_checkpoint_log", "injection_scanner.counts", "pev:passed"}
)

SAVED_VERSION = 1


def is_reserved_scratchpad_key(key: str) -> bool:
    """Return True for framework-private scratchpad keys."""
    return is_reserved_name(key)


class Scratchpad:
    """Named session state shared by the creature, its tools and its plugins.

    What the creature or the user writes is a note, kept in :attr:`notes` and
    shown to the model. What code sets under a name no note has is a code entry:
    readable by name, but in no list a model reads.
    """

    def __init__(self) -> None:
        self.notes = Notes()
        self._code: dict[str, Any] = {}
        self._on_write: Callable[[str, str, int], None] | None = None

    def set_write_observer(self, cb: Callable[[str, str, int], None] | None) -> None:
        """Attach an optional fire-and-forget observer of code entries."""
        self._on_write = cb

    def _emit(self, key: str, action: str, size_bytes: int) -> None:
        """Notify the observer without allowing telemetry to break storage."""
        cb = self._on_write
        if cb is None:
            return
        try:
            cb(key, action, size_bytes)
        except Exception as e:  # pragma: no cover - observer must not fail writes
            logger.warning("scratchpad observer failed", error=str(e), exc_info=True)

    def set(self, key: str, value: Any) -> None:
        """Set an entry from code; a note of that name is changed instead."""
        if isinstance(value, str) and key not in self._code and key in self.notes:
            self.notes.write(key, value, CODE)
            return
        self._code[key] = value
        self._emit(
            key, "set", len(value.encode("utf-8")) if isinstance(value, str) else 0
        )

    def set_as(self, key: str, value: str, by: str) -> None:
        """Set ``key`` for the creature or the user: a note, or the code entry it names."""
        if key in self._code:
            self.set(key, value)
        else:
            self.notes.write(key, value, by)

    def is_code_entry(self, key: str) -> bool:
        """Whether code keeps ``key``, so that no note can have the name."""
        return key in self._code

    def get(self, key: str) -> Any | None:
        """Return a value by key, or ``None`` when absent."""
        if key in self._code:
            return self._code[key]
        note = self.notes.get(key)
        return note.text if note is not None else None

    def delete(self, key: str, by: str = CODE) -> bool:
        """Delete a key and report whether it existed."""
        if key in self._code:
            del self._code[key]
            self._emit(key, "delete", 0)
            return True
        return self.notes.delete(key, by)

    def list_keys(self, include_reserved: bool = False) -> list[str]:
        """Every key, notes first; framework-reserved entries only on request."""
        keys = [*self.notes.current(), *self._code]
        if include_reserved:
            return keys
        return [k for k in keys if not is_reserved_scratchpad_key(k)]

    def clear(self) -> None:
        """Remove every entry, those of code included."""
        self.notes.clear(CODE)
        for key in list(self._code):
            self.delete(key)

    def to_dict(self) -> dict[str, Any]:
        """All notes and unreserved code entries as a new dict."""
        notes = {name: note.text for name, note in self.notes.current().items()}
        return notes | {
            k: v for k, v in self._code.items() if not is_reserved_scratchpad_key(k)
        }

    def to_prompt_section(self) -> str:
        """Render visible scratchpad entries as a system-prompt section."""
        visible = self.to_dict()
        if not visible:
            return ""

        lines = ["## Working Memory\n"]
        for key, value in visible.items():
            if "\n" in value:
                lines.append(f"### {key}\n{value}\n")
            else:
                lines.append(f"- **{key}**: {value}")

        return "\n".join(lines)

    def saved_entries(self) -> dict[str, Any]:
        """What a session stores of this object besides the events of its notes."""
        return {
            "version": SAVED_VERSION,
            "code": {
                k: v for k, v in self._code.items() if not is_reserved_scratchpad_key(k)
            },
            "recorded": self.notes.recorded,
            "earlier": {c.name: c.text for c in self.notes.changes_by(EARLIER)},
            "files": self.notes.saved_files(),
        }

    def restore_code(self, entries: dict[str, Any]) -> None:
        """Put saved code entries back without reporting them as writes."""
        self._code.update(entries)

    def __len__(self) -> int:
        return len(self.list_keys(include_reserved=True))

    def __contains__(self, key: str) -> bool:
        return key in self._code or key in self.notes

    def __repr__(self) -> str:
        return f"Scratchpad(keys={self.list_keys()})"


def entries_until(saved: dict[str, Any], moment: float) -> dict[str, Any]:
    """What :meth:`Scratchpad.saved_entries` gave, without the work after ``moment``."""
    files = [row for row in saved.get("files") or () if row[3] <= moment]
    return {**saved, "files": files}


def split_saved(entries: dict[str, Any]) -> tuple[list[NoteChange], dict[str, Any]]:
    """Notes and code entries of a scratchpad saved before notes existed."""
    changes, code = [], {}
    for name, value in entries.items():
        if is_reserved_name(name):
            continue
        if isinstance(value, str) and name not in _CODE_NAMES:
            changes.append(
                NoteChange(
                    name=name, text=value, by=EARLIER, at=0.0, id=f"earlier:{name}"
                )
            )
        else:
            code[name] = value
    return changes, code
