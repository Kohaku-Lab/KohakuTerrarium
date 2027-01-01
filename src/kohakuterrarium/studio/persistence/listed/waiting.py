"""How much waits for the user in a session: every list of sessions shows this number.

What a restart of KT cut off is one thing of a session for each restart, with the names of
its creatures. Its ``id`` names only the restart, so what one restart did in several
sessions is told once; ``crashed`` says that only the process of the creatures ended,
``unexpected`` that all of KT ended without being told to.
"""

from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from kohakuterrarium.session import run_state
from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.studio.persistence.session_index.folding import (
    PARTS,
    fold,
    with_stop_reasons,
)
from kohakuterrarium.studio.sessions.creature.cut_off import cut_off_id
from kohakuterrarium.studio.sessions.live.auto_resume import auto_resume_enabled
from kohakuterrarium.studio.sessions.live.registry import live_sessions

_NOT_LEFT = (run_state.STOP_USER, run_state.STOP_ELSEWHERE)


def by_restart(found: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """``[{id, creatures, at, crashed, unexpected}]`` of the ``{creature, id, at, crashed,
    unexpected}`` of one session."""
    groups: dict[str, dict[str, Any]] = {}
    for one in found:
        group = groups.setdefault(
            one["id"],
            {"creatures": [], "at": 0.0, "crashed": False, "unexpected": False},
        )
        group["creatures"].append(one["creature"])
        group["at"] = max(group["at"], one.get("at") or 0.0)
        for how in ("crashed", "unexpected"):
            group[how] |= bool(one.get(how))
    return [
        {"id": cut_off_id(restart), **group, "at": group["at"] or None}
        for restart, group in groups.items()
    ]


def of_turns(turns: Iterable[dict[str, Any] | None]) -> list[dict[str, Any]]:
    """What the ``turns`` of the creatures of a running session say."""
    return by_restart(
        {"creature": turn["creature"], **turn["restart"]}
        for turn in turns
        if turn and turn.get("restart")
    )


def noted_in(entry: dict[str, Any]) -> list[dict[str, Any]]:
    """What the file of a session says that KT left to the user before."""
    return by_restart(one for one in entry.get("cut_off") or () if one["noted"])


def left_in_files(rows: list[dict[str, Any]], *, away: Iterable[str] = ()) -> None:
    """Say in ``rows`` that do not run which cut-off turns wait (requires blocking).

    Each has them from its file. One that KT still brings back, or that did not run when
    KT ended, has only what was left to the user before; one in ``away``, whose machine
    tells when it is back, and one stopped by hand has none.
    """
    away, ran = set(away), None
    for row in rows:
        found = row["cut_off"]
        if row["id"] in away or row.get("stop_reason") in _NOT_LEFT:
            found = []
        elif any(not one["noted"] for one in found):
            ran = _ran_last() if ran is None else ran
            names = {row["saved_name"], *(part["name"] for part in row[PARTS])}
            own = [ran[name] for name in names if name in ran]
            stays = row.get("return_failed") or any(map(_stays_closed, own))
            crashed = {one.get("crashed") for one in own}
            found = [
                one if one["noted"] else _how(one, one["id"] in crashed)
                for one in found
                if one["noted"] or stays
            ]
        row["cut_off"] = by_restart(found)


def _how(one: dict[str, Any], crashed: bool) -> dict[str, Any]:
    """``one``, which cut a turn off, with whether only the creatures' process ended."""
    unexpected = bool(one.get("unexpected")) and not crashed
    return {**one, "crashed": crashed, "unexpected": unexpected}


def _ran_last() -> dict[str, dict[str, Any]]:
    """By name, the sessions that should be running."""
    rows = live_sessions().rows()
    return {normalize_session_stem(Path(row["path"])): row for row in rows}


def _stays_closed(row: dict[str, Any]) -> bool:
    """Whether KT does not bring a session that should be running back by itself."""
    is_here = run_state.is_this_boot(row.get("boot_id"))
    return bool(row.get("failed")) or not (auto_resume_enabled() or is_here)


def is_open(entry: dict[str, Any]) -> bool:
    """Whether the user has not ended the session of an index row, and it is no one that
    was removed from its team."""
    return (
        entry.get("conversation_open") is True
        and entry.get("status") != "completed"
        and not entry.get("removed_from")
        and bool(entry.get("name") and entry.get("conversation_id"))
    )


def to_decide(row: dict[str, Any]) -> int:
    """How much waits for the user in the session of a row of the open list."""
    held = row.get("waiting") or ()
    asks = {ask["creature"]: ask.get("count") or 1 for ask in row.get("asks") or ()}
    beside = [
        one
        for one in row.get("questions") or ()
        if not (one.get("wait") and one.get("creature") in held)
    ]
    stopped = row.get("stopped_drives") or ()
    alone = len(beside) + len(stopped) + len(row.get("cut_off") or ())
    return sum(asks.get(name, 1) for name in held) + alone


def to_decide_in_files(parts: Sequence[dict[str, Any]], *, elsewhere: bool) -> int:
    """How much waits in the session with the index rows ``parts``, as its files say.

    ``elsewhere``: another KT process has it open. Requires blocking.
    """
    count, still_open = 0, [part for part in parts if is_open(part)]
    for row in map(with_stop_reasons, fold(still_open, still_open)):
        if elsewhere and row["stop_reason"] == run_state.STOP_CRASH:
            row["stop_reason"] = run_state.STOP_ELSEWHERE
        row |= {"id": row["name"], "saved_name": row["name"]}
        away = [row["id"]] if row["stop_reason"] == run_state.STOP_AWAY else []
        if away:
            row["stopped_drives"] = []
        left_in_files([row], away=away)
        count += to_decide(row)
    return count


__all__ = [
    "by_restart",
    "is_open",
    "left_in_files",
    "noted_in",
    "of_turns",
    "to_decide",
    "to_decide_in_files",
]
