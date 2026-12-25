"""Which histories begin with another one's rows, and how those rows are read."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.session.store.events.carried import INHERITED
from kohakuterrarium.session.store.events.seq_index import event_seq
from kohakuterrarium.session.vault.inherited import InheritingTable
from kohakuterrarium.session.vault.io import key_text, scan_keys

BUDS_KEY = "buds"
# The first event a bud records itself; ``begun`` holds its ``Beginning``.
BUDDED = "budded"


@dataclass(frozen=True)
class Beginning:
    """The history of ``of`` below ``before`` is how that of a bud begins.

    ``through`` is the largest event id in it, and ``runs`` says for each kind of
    sub-agent below which number its runs belong to it.
    """

    of: str
    before: int
    through: int
    runs: Mapping[str, int] = field(default_factory=dict)

    @classmethod
    def read(cls, raw: Any) -> "Beginning | None":
        if not isinstance(raw, Mapping):
            return None
        of, before, through = (raw.get(k) for k in ("of", "before", "through"))
        if not (isinstance(of, str) and of and type(before) is int and before >= 0):
            return None
        runs = raw.get("runs")
        runs = {
            str(role): run
            for role, run in (runs.items() if isinstance(runs, Mapping) else ())
            if type(run) is int
        }
        return cls(of, before, through if type(through) is int else 0, runs)

    def record(self) -> dict[str, Any]:
        return {
            "of": self.of,
            "before": self.before,
            "through": self.through,
            "runs": dict(self.runs),
        }


def beginnings_in(raw: Any) -> dict[str, Beginning]:
    """The beginnings a file's metadata names, by bud."""
    found = raw.items() if isinstance(raw, Mapping) else ()
    read = {str(bud): Beginning.read(one) for bud, one in found}
    return {bud: one for bud, one in read.items() if one is not None and one.of != bud}


class InheritedEvents(InheritingTable):
    """The events of a file, those of an original also under its buds."""

    def __init__(self, raw: Any, begun: dict[str, Beginning]) -> None:
        super().__init__(raw)
        object.__setattr__(self, "_begun", begun)

    def _source(self, key: str) -> tuple[str, str] | None:
        name, marker, number = key.rpartition(":e")
        if not marker or name not in self._begun or not number.isdigit():
            return None
        seq, owner = int(number), name
        while (one := self._begun.get(owner)) is not None and seq < one.before:
            owner = one.of
        return None if owner == name else (f"{owner}:e{number}", owner)

    def _shown_under(self, prefix: str) -> list[str]:
        name, marker, rest = prefix.rpartition(":e")
        one = self._begun.get(name) if marker else None
        if one is None:
            return []
        return [
            f"{name}{text[len(one.of) :]}"
            for key in scan_keys(self, f"{one.of}:e{rest}")
            if (seq := event_seq(text := key_text(key), one.of)) is not None
            and seq < one.before
        ]

    def _as_shown(self, value: Any, owner: str) -> Any:
        return {**value, INHERITED: owner} if isinstance(value, dict) else value


class InheritedRuns(InheritingTable):
    """The sub-agent runs of a file, those of an original also under its buds."""

    def __init__(self, raw: Any, begun: dict[str, Beginning]) -> None:
        super().__init__(raw)
        object.__setattr__(self, "_begun", begun)

    def _source(self, key: str) -> tuple[str, str] | None:
        parts = key.rsplit(":", 3)
        if len(parts) != 4 or parts[0] not in self._begun or not parts[2].isdigit():
            return None
        name, role, number, part = parts
        run, owner = int(number), name
        while (one := self._begun.get(owner)) is not None and run < one.runs.get(
            role, 0
        ):
            owner = one.of
        return None if owner == name else (f"{owner}:{role}:{number}:{part}", owner)

    def _shown_under(self, prefix: str) -> list[str]:
        for name, one in self._begun.items():
            if prefix.startswith(f"{name}:"):
                keys = scan_keys(self, one.of + prefix[len(name) :])
                shown = [name + key_text(key)[len(one.of) :] for key in keys]
                return [key for key in shown if self._source(key) is not None]
        return []


__all__ = [
    "BUDDED",
    "BUDS_KEY",
    "Beginning",
    "InheritedEvents",
    "InheritedRuns",
    "beginnings_in",
]
