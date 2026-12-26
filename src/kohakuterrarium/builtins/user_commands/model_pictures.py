"""``/model pictures``: which model draws for the creature, and what goes along."""

import asyncio
from typing import Any

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.tools.media.chosen import choose_pictures, pictures_of
from kohakuterrarium.llm.pictures.choice import CREATURE_DECIDES, list_pictures
from kohakuterrarium.modules.user_command.base import (
    UserCommandContext,
    UserCommandResult,
    ui_notify,
    ui_select,
)

WORD = "pictures"
_FOLLOW = "default"
_WHOSE = {
    "here": "chosen in this conversation",
    "creature": "from the creature's config",
    "settings": "as in Settings",
    "nobody": "the one you are signed in to",
}


def last_words(say: Any, count: int) -> str:
    """How many of the last pictures go along, in words."""
    if count == CREATURE_DECIDES:
        return say("the creature decides")
    return str(count) if count else say("no pictures")


async def run(args: str, context: UserCommandContext) -> UserCommandResult:
    """``args`` is what follows ``pictures``: nothing, a model, or ``last`` and a number."""
    say, agent = Say.to(context), context.agent
    if agent is None:
        return UserCommandResult(
            error=say("There is no creature here whose model could be switched.")
        )
    now = await pictures_of(agent)
    if not now["has"]:
        return UserCommandResult(error=say("This creature has no tool for pictures."))
    word, _, rest = args.partition(" ")
    try:
        if word == "last":
            await choose_pictures(agent, {"last_pictures": _count(say, rest.strip())})
        elif word:
            model = None if word == _FOLLOW else word
            await choose_pictures(agent, {"model": model})
        else:
            return await _listed(say, now)
    except ValueError as exc:
        return UserCommandResult(error=str(exc))
    now = await pictures_of(agent)
    told = say("Pictures: {model}", model=_now(say, now))
    if word == "last":
        told = say(
            "Last pictures that go along: {count}",
            count=last_words(say, now["last_pictures"]),
        )
    return UserCommandResult(output=told, data=ui_notify(told, level="success"))


def _count(say: Any, text: str) -> int | None:
    if text == _FOLLOW:
        return None
    if text == "creature":
        return CREATURE_DECIDES
    if not text.isdecimal():
        raise ValueError(
            say("Say how many: /model pictures last 0-16, creature or default")
        )
    return int(text)


def _now(say: Any, now: dict[str, Any]) -> str:
    if not now["model"]:
        return say("none yet")
    return f"{now['model']} ({say(_WHOSE[now['whose']])})"


async def _listed(say: Any, now: dict[str, Any]) -> UserCommandResult:
    rows = [one.to_dict() for one in await asyncio.to_thread(list_pictures)]
    rows = [one for one in rows if one["available"]]
    count = last_words(say, now["last_pictures"])
    lines = [
        say("Pictures: {model}", model=_now(say, now)),
        say("Last pictures that go along: {count}", count=count),
        "",
    ]
    if not rows:
        lines.append(say("No service that draws is signed in or has a key."))
    for one in rows:
        mark = " *" if one["selector"] == now["model"] else ""
        lines.append(f"  {one['selector']:<44} {one['name']}{mark}")
    lines += [
        "",
        say(
            "Switch: /model pictures <provider>/<model>, or default to follow Settings; "
            "/model pictures last 0-16, creature or default"
        ),
    ]
    options = [
        {
            "value": f"{WORD} {one['selector']}",
            "label": f"{one['name']} · {one['provider_title']}",
            "model": one["model"],
            "provider": one["provider"],
            "selected": one["selector"] == now["model"],
        }
        for one in rows
    ]
    current = f"{WORD} {now['model']}" if now["model"] else ""
    select = ui_select(say("Pictures"), options, current=current, action="model")
    return UserCommandResult(output="\n".join(lines), data=select)


__all__ = ["WORD", "last_words", "run"]
