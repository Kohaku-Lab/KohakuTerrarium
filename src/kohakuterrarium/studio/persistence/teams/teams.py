"""Which saved sessions, on several machines, are one team.

They are when each of them names the other: one that left a team, or was resumed
without it, names it no more. A team is called after its smallest name, also while it
runs.
"""

from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.session.machines.holder import (
    HOST_NODE,
    TEAM_KEY,
    TEAM_WAS_KEY,
    members_at,
)
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.target import SUCCESSOR_KEY, merged_into
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# The saved sessions that one names as its team, each with its machine.
Named = Mapping[str, str]


@dataclass(frozen=True)
class Part:
    """The session that one machine has of a team; ``path`` is None when it is gone."""

    name: str
    node: str
    path: Path | None


def named_by(meta: Mapping[str, Any]) -> dict[str, str]:
    """The team a saved session names, by file name; none when it went into another."""
    return {} if merged_into(meta) else _by_file(meta.get(TEAM_KEY))


def _by_file(members: Any) -> dict[str, str]:
    if not isinstance(members, list):
        return {}
    return {
        str(one.get("file") or one["sid"]): str(one.get("on_node") or HOST_NODE)
        for one in members
        if isinstance(one, dict) and one.get("sid")
    }


def team_of(
    name: str, look: Callable[[str], Named | None]
) -> tuple[list[str], dict[str, str]]:
    """The sessions that are one with ``name``, the first one leads, and those gone.

    ``look`` gives what a session names, or None when there is no such session.
    """
    found, gone, left = {name}, {}, [name]
    while left:
        here = left.pop()
        for other, node in (look(here) or {}).items():
            if other in found or other in gone:
                continue
            theirs = look(other)
            if theirs is None:
                gone[other] = node
            elif here in theirs:
                found.add(other)
                left.append(other)
    return sorted(found), dict(sorted(gone.items()))


def parts_of(
    path: Path, find: Callable[[str], Path | None], names: Named | None = None
) -> list[Part]:
    """The parts of the team that the session at ``path`` is in, those gone last.

    A session without a team is its only part. ``find`` gives the file of a session,
    ``names`` whom the one at ``path`` names, which is not read then.
    """
    own = normalize_session_stem(path)
    files: dict[str, Path | None] = {own: path}
    known: dict[str, Named | None] = {} if names is None else {own: names}

    def look(name: str) -> Named | None:
        if name not in known:
            file = files.setdefault(name, find(name)) if name != own else path
            known[name] = None if file is None else _read(file)
        return known[name]

    names, gone = team_of(own, look)
    nodes = {one: node for team in known.values() for one, node in (team or {}).items()}
    return [
        *(Part(one, nodes.get(one, HOST_NODE), files[one]) for one in names),
        *(Part(one, node, None) for one, node in gone.items()),
    ]


def _read(path: Path) -> Named:
    try:
        return named_by(read_session_meta(path, keys=(TEAM_KEY, SUCCESSOR_KEY)))
    except Exception as exc:  # noqa: BLE001 - who opens the file says what is wrong
        logger.info("the team of a session is not read", path=str(path), error=str(exc))
        return {}


def who_names(name: str, files: Iterable[Path]) -> Path | None:
    """The first of ``files`` whose session has ``name`` in its team."""
    return next((path for path in files if name in _read(path)), None)


def had_team(path: Path) -> bool:
    """Whether the session at ``path`` was one of a team before, which it says."""
    return bool(read_session_meta(path, keys=(TEAM_WAS_KEY,)).get(TEAM_WAS_KEY))


def parts_then(
    begins: Part,
    now: Sequence[Part],
    moment: float,
    find: Callable[[str], Path | None],
) -> tuple[list[Part], list[Part]]:
    """The other parts that the team of ``begins`` had at ``moment``, and those gone.

    ``now`` are its parts today. ``find`` gives the file of a session.
    """
    known = {part.name: part for part in now}
    found, gone, left = {begins.name: begins}, {}, [begins]
    while left:
        here = left.pop()
        for name, node in _named_then(here.path, moment).items():
            if name in found or name in gone:
                continue
            path = known[name].path if name in known else find(name)
            part = Part(name, node, path)
            if path is None:
                gone[name] = part
            elif name in known or _names_one(path, moment, found, find):
                found[name] = part
                left.append(part)
    return [found[name] for name in sorted(found.keys() - {begins.name})], [
        gone[name] for name in sorted(gone)
    ]


_OF_A_TEAM = (TEAM_KEY, TEAM_WAS_KEY, "merged_at", "split_at")


def _named_then(path: Path, moment: float) -> dict[str, str]:
    return _by_file(members_at(read_session_meta(path, keys=_OF_A_TEAM), moment))


def _names_one(
    path: Path,
    moment: float,
    found: Collection[str],
    find: Callable[[str], Path | None],
) -> bool:
    """Whether the session at ``path`` named one of ``found`` at ``moment``, also by a
    name from before it was merged."""
    for name in _named_then(path, moment):
        for _ in range(8):
            if name in found:
                return True
            file = find(name)
            meta = (
                {} if file is None else read_session_meta(file, keys=(SUCCESSOR_KEY,))
            )
            if (into := merged_into(meta)) is None:
                break
            name = normalize_session_stem(into)
    return False


__all__ = [
    "Named",
    "Part",
    "had_team",
    "named_by",
    "parts_of",
    "parts_then",
    "team_of",
    "who_names",
]
