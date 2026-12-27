"""The one description of setup that every screen draws."""

import platform
from pathlib import Path
from typing import Any

from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.studio.lessons.lessons import WAYS
from kohakuterrarium.studio.setup import approvals, installs, readiness, start
from kohakuterrarium.studio.setup.detect import Sources
from kohakuterrarium.studio.setup.known_programs import PROGRAMS
from kohakuterrarium.studio.setup.offers import STARTER_OFFER
from kohakuterrarium.studio.setup.state import SetupState
from kohakuterrarium.studio.setup.texts import language, message, text
from kohakuterrarium.utils.config_dir import own_home
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.platform.mobile_sandbox import is_mobile_profile

all_taken = deferred("kohakuterrarium.studio.setup.tutorial.lessons:all_taken")


def build(
    state: SetupState, sources: Sources | None, *, lang: str, here: Path | None
) -> dict[str, Any]:
    """Everything a screen shows, as plain data in ``lang``.

    ``sources`` is None until detection ran. Texts carry their key and values
    next to the finished sentence.
    """
    model = readiness.usable_model()
    creature = start.creature(state)
    folder = start.start_folder(here)
    host = platform.node() or "localhost"
    connected = readiness.connected(state)
    practiced = start.practice_folder()
    practice = folder == practiced
    ask = "ask" if approvals.asks() else "free"
    prepared = connected and not model
    return {
        "audience": "owner",
        "language": language(lang),
        "host_name": host,
        "needed": readiness.needed(state),
        "connected": connected,
        "fresh": readiness.unfinished(state),
        "beginning": readiness.may_begin(state),
        "installs": installs.rows(lang),
        "step": _step(state),
        "model": model,
        "searched": sources is not None,
        "found": [
            {**source.view(lang), "part": "found"}
            for source in (sources.found if sources else ())
        ],
        "other": [
            {**source.view(lang), "part": source.part}
            for source in (sources.other if sources else ())
        ],
        "starter": STARTER_OFFER.view(lang),
        "way": _way(lang),
        "start": _start(lang, state),
        "lessons_over": all_taken(state.lessons_done),
        "approvals": _approvals(lang, later=state.approvals_later),
        "logins": _logins(lang),
        "practice": str(practiced) if practiced.is_dir() else "",
        "defaults": {
            "creature": creature,
            "folder": str(folder),
            "practice": practice,
            "approvals": ask,
            "approvals_text": message(f"default.approvals.{ask}", lang),
            "creature_text": message("default.creature", lang, name=_name(creature)),
            "folder_text": message(
                "default.folder.practice" if practice else "default.folder",
                lang,
                path=str(folder),
            ),
        },
        "texts": {
            "title": message("view.title", lang),
            "intro": message(
                "view.intro.connected" if connected else "view.intro", lang
            ),
            "host": message("view.host", lang, host=host),
            "found": message(
                "view.found.phone" if is_mobile_profile() else "view.found", lang
            ),
            "subscriptions": message("view.subscriptions", lang),
            "other": message("view.other", lang),
            "recommended": message("view.recommended", lang),
            "ready_title": message("view.ready.title", lang),
            "ready": message("view.ready.detail", lang, model=model or _name(creature)),
            "first_message": message("view.first_message", lang),
            "demo_title": message("view.demo.title", lang),
            "demo": message("view.demo.detail", lang),
            "tutorial_title": message("view.tutorial.title", lang),
            "tutorial": message(
                "view.tutorial.program" if prepared else "view.tutorial.detail",
                lang,
                name=_program_name(creature),
            ),
        },
    }


def build_guest(reason: str, *, lang: str, needed: bool) -> dict[str, Any]:
    """What somebody sees who may not set up this KT.

    ``reason`` is ``not_ready``, ``admin_first``, ``admin_token`` or ``sign_in``.
    """
    detail = message(f"view.{reason}.detail", lang, example="NAME")
    if reason == "admin_first" and own_home():
        detail["text"] += " --home-dir FOLDER\n" + text("view.own_home", lang)
    return {
        "audience": "guest",
        "reason": reason,
        "language": language(lang),
        "needed": needed,
        "way": _way(lang),
        "texts": {
            "title": message(f"view.{reason}.title", lang),
            "detail": detail,
        },
    }


def _step(state: SetupState) -> str:
    if state.lesson:
        return "tutorial"
    if not readiness.connected(state):
        return "model"
    return "done" if state.first_answer else "ready"


def _way(lang: str) -> dict[str, Any]:
    """The first question to somebody new: one creature, or a Gems."""
    return {
        "title": message("way.title", lang),
        "options": [
            {
                "id": name,
                "title": message(f"way.{name}.title", lang),
                "detail": message(f"way.{name}.detail", lang),
            }
            for name in WAYS
        ],
    }


def _start(lang: str, state: SetupState) -> dict[str, Any]:
    """The ways to begin; the creature of a program goes before those of kt-biome, which
    need a model of KT."""
    own = "" if readiness.usable_model() else readiness.own_creature(state)
    values = {"name": _program_name(own)}
    options = [
        {
            "id": name,
            "title": message(f"start.{key}.title", lang, **values),
            "detail": message(f"start.{key}.detail", lang, **values),
        }
        for name, key in (("ready", "program" if own else "ready"), ("own", "own"))
    ]
    return {
        "title": message("start.title", lang),
        "options": options,
        "package": start.STARTER_PACKAGE,
        "available": bool(own) or start.ready_made_available(),
    }


def _program_name(creature: str) -> str:
    named = (p.name for p in PROGRAMS.values() if creature and p.creature == creature)
    return next(named, "")


def _approvals(lang: str, *, later: bool) -> dict[str, Any]:
    """The question whether creatures ask, and what holds now."""
    return {
        "answered": later or approvals.answered(),
        "chosen": "ask" if approvals.asks() else "free",
        "title": message("approvals.title", lang),
        "detail": message("approvals.detail", lang),
        "options": [
            {
                "id": name,
                "title": message(f"approvals.{name}.title", lang),
                "detail": message(f"approvals.{name}.detail", lang),
            }
            for name in ("ask", "free")
        ],
    }


def _logins(lang: str) -> list[dict[str, Any]]:
    """The logins of other applications that KT reads now."""
    return [
        {
            "source": source,
            "title": message(f"source.{source}.title", lang),
            "path": login_consent.shown_path(source),
        }
        for source in login_consent.SOURCES
        if login_consent.allowed(source) and login_consent.found(source)
    ]


def _name(creature: str) -> str:
    return creature.rstrip("/").rsplit("/", 1)[-1]


__all__ = ["build", "build_guest"]
