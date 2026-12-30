"""What a client is shown of a Gem."""

from typing import Any

from kohakuterrarium.studio.gems.host.gem import LivingGem
from kohakuterrarium.studio.gems.record.model import Gem
from kohakuterrarium.studio.gems.record.settings import (
    IDEAS,
    RHYTHMS,
    GemSettings,
)
from kohakuterrarium.studio.gems.rhythm import plan
from kohakuterrarium.studio.gems.rhythm.times import (
    WAKE_FORMS,
    in_window,
    offset_of,
    say_rule,
    zone_of,
)
from kohakuterrarium.studio.gems.talk.prompt import RHYTHM
from kohakuterrarium.studio.gems.talk.last_words import says_more
from kohakuterrarium.studio.gems.talk.reasons import trouble, why
from kohakuterrarium.studio.manage.record.work import WorkItem
from kohakuterrarium.utils.deferred import deferred

inline_ui_text = deferred("kohakuterrarium.builtins.kt_ui.inline_text:inline_ui_text")


def diary_entry(noted: dict[str, Any]) -> dict[str, Any]:
    """One entry of the diary, with its reasons and what stopped it told apart;
    ``repeats``: its last words say nothing it had not sent the user before them."""
    reasons = [why(reason) for reason in noted["reasons"]]
    sent = [
        one.get("text") or "" for one in noted.get("did", ()) if one["do"] == "told"
    ]
    return {
        **noted,
        "why": reasons,
        "trouble": trouble(noted["error"]),
        "repeats": bool(sent) and not says_more(noted.get("said", ""), sent),
    }


def row(living: LivingGem) -> dict[str, Any]:
    """One line of the list of Gems: who, what it does now, when it wakes next."""
    gem, state = living.gem, living.gem.state
    living.desk.note_answers()
    cause = living.next()
    unopened = [r for r in living.folder.results if not r["opened"]]
    return {
        **_who(gem),
        "model": living.session.model.chosen,
        "state": living.state(),
        "session_id": living.session.id,
        "creature_id": state.creature_id,
        "figure": state.figure,
        "quiet_hours": _in_quiet_hours(living),
        "next_wake": {
            "at": cause.at,
            "reason": cause.reason,
            "item": cause.item,
            "why": why(cause.reason),
        },
        "last_wake": state.last_wake,
        "rest_until": state.rest_until,
        "error": state.error,
        "trouble": trouble(state.error),
        "failures": state.failures,
        "open_entries": len(living.folder.work.open()),
        "unopened_results": len(unopened),
        "ringing": _ringing(living),
        "questions": questions(living),
    }


def _in_quiet_hours(living: LivingGem) -> bool:
    settings = living.gem.settings
    zone = zone_of(settings.timezone)
    return in_window(living.now(), settings.quiet_from, settings.quiet_to, zone)


def elsewhere_row(gem: Gem) -> dict[str, Any]:
    """The line of a Gem that lives in another KT process."""
    nothing = {"session_id": "", "next_wake": None, "ringing": [], "questions": []}
    return {**_who(gem), **nothing, "state": "elsewhere"}


def questions(living: LivingGem) -> list[dict[str, Any]]:
    """What it asks the user and nobody answered yet, as it was put."""
    creature = living.session.creature
    if creature is None:
        return []
    desk = creature.agent.output_router.widgets.questions
    return [
        {
            "id": event.id,
            "type": event.type,
            "spec": event.payload,
            "at": event.payload["asked_at"],
        }
        for event in desk.open_events()
        if not event.payload.get("inherited")
    ]


def whole(living: LivingGem) -> dict[str, Any]:
    """Everything the setup of a Gem shows."""
    settings = living.gem.settings
    ahead = offset_of(living.now(), zone_of(settings.timezone))
    return {
        **row(living),
        "settings": settings.to_dict(),
        # How long its conversation gets with its model; 0 while that is not known.
        "length": living.session.model.length_held,
        "utc_offset": int(ahead.total_seconds() // 60),
    }


def entry(item: WorkItem, settings: GemSettings) -> dict[str, Any]:
    """One entry of the list; ``wake_text`` can be written back as ``wake``."""
    zone = zone_of(settings.timezone)
    text = say_rule(item.wake, zone) if item.wake else ""
    return {**item.to_dict(), "wake_text": text}


def options(*, everywhere: bool, git: bool, memory: str) -> dict[str, Any]:
    """What the setup can offer; ``everywhere``: whether a Gem may read any file, ``git``:
    whether a project of this machine is in a git folder, ``memory``: how far what remembers
    earlier things is, as ``earlier.standing`` says it."""
    return {
        "git": git,
        "memory": memory,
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
    return [
        {
            **{key: result[key] for key in ("id", "at", "ring_at")},
            "text": inline_ui_text(result["text"]),
        }
        for result in due
    ]


def _who(gem: Gem) -> dict[str, Any]:
    names = ("id", "name", "creature", "model", "look", "purpose", "looks_after")
    return {name: getattr(gem, name) for name in names}


__all__ = [
    "diary_entry",
    "elsewhere_row",
    "entry",
    "options",
    "questions",
    "row",
    "whole",
]
