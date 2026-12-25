"""The sessions that a saved session records: made from it, made of it, or its team."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.target import SUCCESSOR_KEY
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem

_KEYS = (
    "session_id",
    "lineage",
    "parent_session_ids",
    "forked_children",
    "cluster_members",
    SUCCESSOR_KEY,
)


@dataclass(frozen=True)
class Relations:
    """The names of one saved session, and those of the sessions it records.

    ``copies`` are the files of what was made from it.
    """

    names: frozenset[str]
    parents: frozenset[str]
    others: frozenset[str]
    copies: tuple[Path, ...]

    @classmethod
    def read(cls, path: Path) -> "Relations":
        """What the session file at ``path`` records; raises when that is unreadable."""
        return cls.of(path, read_session_meta(path, keys=_KEYS))

    @classmethod
    def of(cls, path: Path, meta: Mapping[str, Any]) -> "Relations":
        """What the session at ``path`` records by its metadata."""
        fork = (meta.get("lineage") or {}).get("fork") or {}
        made = [
            *_rows(meta.get("forked_children"), "session_id"),
            *_rows((meta.get(SUCCESSOR_KEY) or {}).get("targets"), "session_id"),
        ]
        copies = tuple(Path(one["path"]) for one in made if one.get("path"))
        return cls(
            _known(normalize_session_stem(path), meta.get("session_id")),
            _known(
                fork.get("parent_session_id"),
                _stem(fork.get("parent_path")),
                *(meta.get("parent_session_ids") or ()),
            ),
            _known(
                *(one.get("session_id") for one in made),
                *map(normalize_session_stem, copies),
                *(one.get("sid") for one in _rows(meta.get("cluster_members"), "sid")),
            ),
            copies,
        )

    @classmethod
    def from_dict(cls, kept: Mapping[str, list[str]]) -> "Relations":
        """The relations that :meth:`to_dict` gave."""
        names, parents, others = (
            frozenset(kept.get(key) or ()) for key in ("names", "parents", "others")
        )
        return cls(names, parents, others, tuple(map(Path, kept.get("copies") or ())))

    def to_dict(self) -> dict[str, list[str]]:
        """What there is, as plain text."""
        kept = {
            "names": sorted(self.names),
            "parents": sorted(self.parents),
            "others": sorted(self.others),
            "copies": [str(path) for path in self.copies],
        }
        return {key: found for key, found in kept.items() if found}

    @property
    def related(self) -> frozenset[str]:
        return (self.parents | self.others) - self.names


def _rows(saved: Any, name: str) -> list[dict[str, Any]]:
    """The rows of a saved list; one that is only text is its ``name``."""
    return [one if isinstance(one, dict) else {name: one} for one in saved or ()]


def _known(*names: Any) -> frozenset[str]:
    return frozenset(str(name) for name in names if name)


def _stem(path: Any) -> str:
    return normalize_session_stem(Path(path)) if path else ""


__all__ = ["Relations"]
