"""Symbionts as HTTP clients see them."""

from typing import Any

from kohakuterrarium.studio.symbionts.messages import last_deed
from kohakuterrarium.studio.symbionts.record import Symbiont, SymbiontFolder
from kohakuterrarium.studio.symbionts.symbiont import LivingSymbiont

# In so many entries the last thing it did is looked for.
LOOKS_BACK = 50
# What the user said to it.
_BY_USER = ("user", "answered")


def row(one: LivingSymbiont) -> dict[str, Any]:
    """One with a key, for lists; ``here`` is false when it was silent for long.

    ``unheard`` is since when it has not read words of the user; ``questions`` are the entries of the timeline that wait for the user.
    """
    return {
        **_about(one.folder, one.symbiont),
        "here": one.is_here,
        **one.hearing.facts(),
        "questions": one.questions.open(),
    }


def past_row(folder: SymbiontFolder, symbiont: Symbiont) -> dict[str, Any]:
    away = {"here": False, "waiting": False, "works": False, "questions": []}
    away["deaf_since"] = symbiont.state.last_seen
    return {**_about(folder, symbiont), **away}


def _about(folder: SymbiontFolder, symbiont: Symbiont) -> dict[str, Any]:
    state = symbiont.state
    unread = [e for e in folder.timeline.after(state.read) if e["kind"] == "told"]
    from_user = (e for e in folder.timeline.after(state.heard) if e["kind"] in _BY_USER)
    return {
        "id": symbiont.id,
        "name": symbiont.name,
        "left": state.left,
        "joined": state.joined,
        "last_seen": state.last_seen,
        "unread": len(unread),
        "unheard": next((entry["at"] for entry in from_user), None),
        "open_work": len(folder.work.open()),
        "last": last_deed(folder.timeline.page(LOOKS_BACK), symbiont.name),
    }


def timeline(
    folder: SymbiontFolder, limit: int, before: int | None = None
) -> dict[str, Any]:
    """The newest entries below ``before``, newest first."""
    entries = folder.timeline.page(limit, before)
    more = bool(entries) and bool(folder.timeline.page(1, entries[-1]["seq"]))
    return {"entries": entries, "more": more}


def work(folder: SymbiontFolder) -> list[dict[str, Any]]:
    return [item.to_dict() for item in folder.work]


__all__ = ["past_row", "row", "timeline", "work"]
