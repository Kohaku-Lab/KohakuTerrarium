"""What a client is shown of a Gem."""

from typing import Any

from kohakuterrarium.studio.gems.host.gem import LivingGem
from kohakuterrarium.studio.gems.record.model import Gem
from kohakuterrarium.studio.gems.record.settings import (
    IDEAS,
    PLACES,
    RHYTHMS,
    GemSettings,
)
from kohakuterrarium.studio.gems.record.work import WorkItem
from kohakuterrarium.studio.gems.rhythm.plan import SLOTS
from kohakuterrarium.studio.gems.rhythm.times import WAKE_FORMS, say_rule, zone_of
from kohakuterrarium.studio.gems.talk.prompt import RHYTHM


def row(living: LivingGem) -> dict[str, Any]:
    """One line of the list of Gems: who, what it does now, when it wakes next."""
    gem, state = living.gem, living.gem.state
    cause = living.next()
    unopened = [r for r in living.folder.results if not r["opened"]]
    return {
        **_who(gem),
        "state": living.state(),
        "session_id": living.session.id,
        "next_wake": {"at": cause.at, "reason": cause.reason, "item": cause.item},
        "last_wake": state.last_wake,
        "rest_until": state.rest_until,
        "error": state.error,
        "failures": state.failures,
        "open_entries": len(living.folder.work.open()),
        "unopened_results": len(unopened),
    }


def elsewhere_row(gem: Gem) -> dict[str, Any]:
    """The line of a Gem that lives in another KT process."""
    return {**_who(gem), "state": "elsewhere", "session_id": "", "next_wake": None}


def whole(living: LivingGem) -> dict[str, Any]:
    """Everything the setup of a Gem shows."""
    return {**row(living), "settings": living.gem.settings.to_dict()}


def entry(item: WorkItem, settings: GemSettings) -> dict[str, Any]:
    """One entry of the list; ``wake_text`` can be written back as ``wake``."""
    zone = zone_of(settings.timezone)
    text = say_rule(item.wake, zone) if item.wake else ""
    return {**item.to_dict(), "wake_text": text}


def options() -> dict[str, Any]:
    """What the setup can offer."""
    return {
        "rhythms": [
            {"id": name, "slots": list(SLOTS[name]), "about": RHYTHM[name]}
            for name in RHYTHMS
        ],
        "own_ideas": list(IDEAS),
        "places": list(PLACES),
        "wake_forms": WAKE_FORMS,
        "defaults": GemSettings().to_dict(),
    }


def _who(gem: Gem) -> dict[str, Any]:
    names = ("id", "name", "creature", "model", "color", "purpose", "looks_after")
    return {name: getattr(gem, name) for name in names}


__all__ = ["elsewhere_row", "entry", "options", "row", "whole"]
