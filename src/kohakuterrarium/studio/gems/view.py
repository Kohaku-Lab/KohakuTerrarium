"""What a client is shown of a Gem."""

from typing import Any

from kohakuterrarium.studio.gems.host.gem import ASKED, LETTER, NEWS, WROTE, LivingGem
from kohakuterrarium.studio.gems.record.model import Gem
from kohakuterrarium.studio.gems.record.settings import (
    IDEAS,
    RHYTHMS,
    GemSettings,
)
from kohakuterrarium.studio.gems.rhythm import plan
from kohakuterrarium.studio.gems.rhythm.times import WAKE_FORMS, say_rule, zone_of
from kohakuterrarium.studio.gems.talk.prompt import RHYTHM
from kohakuterrarium.studio.manage.record.work import WorkItem

# What the words for a reason are about, for a client that says it in its own words.
WHY = {
    plan.FIRST: "first",
    plan.MORNING: "morning",
    plan.LOOK: "look",
    plan.EVENING: "evening",
    plan.WEEK: "week",
    plan.FLOOR: "day",
    plan.RETRY: "again",
    plan.STEADY: "list",
    ASKED: "asked",
    NEWS: "news",
    LETTER: "letter",
    WROTE: "letter",
}


def why(reason: str) -> dict[str, str]:
    """A reason to wake as its ``kind`` and, where it has some, its own ``text``."""
    if reason in WHY:
        return {"kind": WHY[reason], "text": ""}
    if reason.startswith(plan.CHOSEN):
        text = reason.removeprefix(plan.CHOSEN)
        return {"kind": "chosen", "text": "" if text == plan.NO_REASON else text}
    _item, due, what = reason.partition(plan.DUE)
    return {"kind": "item", "text": what} if due else {"kind": "other", "text": reason}


def diary_entry(noted: dict[str, Any]) -> dict[str, Any]:
    """One entry of the diary, with its reasons told apart."""
    return {**noted, "why": [why(reason) for reason in noted["reasons"]]}


def row(living: LivingGem) -> dict[str, Any]:
    """One line of the list of Gems: who, what it does now, when it wakes next."""
    gem, state = living.gem, living.gem.state
    cause = living.next()
    unopened = [r for r in living.folder.results if not r["opened"]]
    return {
        **_who(gem),
        "state": living.state(),
        "session_id": living.session.id,
        "next_wake": {
            "at": cause.at,
            "reason": cause.reason,
            "item": cause.item,
            "why": why(cause.reason),
        },
        "last_wake": state.last_wake,
        "rest_until": state.rest_until,
        "error": state.error,
        "failures": state.failures,
        "open_entries": len(living.folder.work.open()),
        "unopened_results": len(unopened),
        "ringing": _ringing(living),
    }


def elsewhere_row(gem: Gem) -> dict[str, Any]:
    """The line of a Gem that lives in another KT process."""
    nothing = {"session_id": "", "next_wake": None, "ringing": []}
    return {**_who(gem), **nothing, "state": "elsewhere"}


def whole(living: LivingGem) -> dict[str, Any]:
    """Everything the setup of a Gem shows."""
    return {**row(living), "settings": living.gem.settings.to_dict()}


def entry(item: WorkItem, settings: GemSettings) -> dict[str, Any]:
    """One entry of the list; ``wake_text`` can be written back as ``wake``."""
    zone = zone_of(settings.timezone)
    text = say_rule(item.wake, zone) if item.wake else ""
    return {**item.to_dict(), "wake_text": text}


def options(*, everywhere: bool) -> dict[str, Any]:
    """What the setup can offer; ``everywhere``: whether a Gem may read any file."""
    return {
        "everywhere": everywhere,
        "rhythms": [
            {"id": name, "slots": list(plan.SLOTS[name]), "about": RHYTHM[name]}
            for name in RHYTHMS
        ],
        "own_ideas": list(IDEAS),
        "wake_forms": WAKE_FORMS,
        "defaults": GemSettings().to_dict(),
    }


def _ringing(living: LivingGem) -> list[dict[str, Any]]:
    """What an app may show a notification for; it remembers itself what it showed."""
    if not living.gem.settings.app_notices:
        return []
    due = living.folder.results.ringing(living.now())
    return [{key: result[key] for key in ("id", "at", "text")} for result in due]


def _who(gem: Gem) -> dict[str, Any]:
    names = ("id", "name", "creature", "model", "color", "purpose", "looks_after")
    return {name: getattr(gem, name) for name in names}


__all__ = ["diary_entry", "elsewhere_row", "entry", "options", "row", "whole", "why"]
