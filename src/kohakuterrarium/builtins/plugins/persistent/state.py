"""Persisted state of persistent mode: the switch, the pause and what is due."""

from dataclasses import asdict, dataclass, field
from typing import Any

# The plugin's own wake kinds; a model-scheduled wake is ``WAKE``.
WAKE = "wake"
FALLBACK = "fallback"
CONFIRM = "confirm"


@dataclass
class Wake:
    """One wake the model scheduled for itself."""

    wake_id: str
    due: float
    note: str
    created: float


@dataclass
class PersistentState:
    """What persistent mode remembers for one creature, across resume."""

    on: bool = False
    since: float = 0.0
    paused: bool = False
    last_turn_end: float = 0.0
    # The plugin's own pending wake: ``FALLBACK`` or ``CONFIRM``, empty for none.
    check_kind: str = ""
    check_due: float = 0.0
    wakes: list[Wake] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Any) -> "PersistentState":
        """Rebuild from stored data; anything unreadable yields the default."""
        if not isinstance(data, dict):
            return cls()
        try:
            wakes = [
                Wake(
                    wake_id=str(item["wake_id"]),
                    due=float(item["due"]),
                    note=str(item.get("note", "")),
                    created=float(item.get("created", 0.0)),
                )
                for item in data.get("wakes") or []
            ]
            return cls(
                on=bool(data.get("on", False)),
                since=float(data.get("since", 0.0)),
                paused=bool(data.get("paused", False)),
                last_turn_end=float(data.get("last_turn_end", 0.0)),
                check_kind=str(data.get("check_kind", "")),
                check_due=float(data.get("check_due", 0.0)),
                wakes=wakes,
            )
        except (KeyError, TypeError, ValueError):
            return cls()

    def next_due(self) -> float | None:
        """The earliest time anything is due, or ``None`` when nothing is pending."""
        times = [wake.due for wake in self.wakes]
        if self.check_kind:
            times.append(self.check_due)
        return min(times) if times else None

    def clear_check(self) -> None:
        self.check_kind = ""
        self.check_due = 0.0
