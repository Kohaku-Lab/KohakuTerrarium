"""The turns that a restart of KT cut off and that wait for the user, in the open sessions.

Of a session they are one thing for each restart, with the names of its creatures. Its
``id`` names only the restart, so what one restart did in several sessions is told once.
"""

from collections.abc import Iterable
from pathlib import Path
from typing import Any

from kohakuterrarium.api.restore_setting import auto_resume_enabled
from kohakuterrarium.session import run_state
from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.studio.sessions.creature.cut_off import cut_off_id
from kohakuterrarium.studio.sessions.live import live_sessions

_NOT_LEFT = (run_state.STOP_USER, run_state.STOP_ELSEWHERE)


def by_restart(found: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """``[{id, creatures, at}]`` of the ``{creature, id, at}`` of one session."""
    groups: dict[str, dict[str, Any]] = {}
    for one in found:
        group = groups.setdefault(one["id"], {"creatures": [], "at": 0.0})
        group["creatures"].append(one["creature"])
        group["at"] = max(group["at"], one.get("at") or 0.0)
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
    away, left = set(away), None
    for row in rows:
        found = row["cut_off"]
        if row["id"] in away or row.get("stop_reason") in _NOT_LEFT:
            found = []
        elif any(not one["noted"] for one in found) and not row.get("return_failed"):
            left = _stays_closed() if left is None else left
            names = {row["saved_name"], *(part["name"] for part in row["parts"])}
            if names.isdisjoint(left):
                found = [one for one in found if one["noted"]]
        row["cut_off"] = by_restart(found)


def _stays_closed() -> set[str]:
    """The sessions that ran when KT ended and that it does not bring back by itself."""
    resumes = auto_resume_enabled()
    return {
        normalize_session_stem(Path(row["path"]))
        for row in live_sessions().rows()
        if row.get("failed")
        or not (resumes or run_state.is_this_boot(row.get("boot_id")))
    }


__all__ = ["by_restart", "left_in_files", "noted_in", "of_turns"]
