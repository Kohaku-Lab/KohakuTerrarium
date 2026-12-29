"""``/model key``: which key of the model's provider the conversation uses first."""

import asyncio
from typing import Any

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.modules.user_command.base import (
    UserCommandContext,
    UserCommandResult,
    ui_notify,
    ui_select,
)

WORD = "key"
_FOLLOW = "default"
# By the kind of ``KeyState``.
STATES = {
    "limited": "rests for a moment",
    "spent": "nothing left",
    "wrong": "not accepted",
}


def name_of(say: Any, name: str) -> str:
    """How a key is called; one without a name is the first one ever."""
    return name or say("Key 1")


async def run(args: str, context: UserCommandContext) -> UserCommandResult:
    """``args`` is what follows ``key``: nothing, a name, or ``default``."""
    say, agent = Say.to(context), context.agent
    if agent is None or not hasattr(agent, "keys_now"):
        return UserCommandResult(
            error=say("There is no creature here whose model could be switched.")
        )
    now = await asyncio.to_thread(agent.keys_now)
    if not now["keys"]:
        return UserCommandResult(error=say("The model here is not used with a key."))
    if not args:
        return _listed(say, now)
    key_id = "" if args == _FOLLOW else _id_of(say, now, args)
    if key_id is None:
        return UserCommandResult(error=say("There is no key “{key}” here.", key=args))
    await asyncio.to_thread(agent.choose_key, key_id)
    if not key_id:
        told = say("The keys are used in the order of Settings.")
    else:
        name = next(one["name"] for one in now["keys"] if one["id"] == key_id)
        told = say("This key comes first now: {key}", key=name_of(say, name))
    return UserCommandResult(output=told, data=ui_notify(told, level="success"))


def _id_of(say: Any, now: dict[str, Any], asked: str) -> str | None:
    """The id of the key that is called ``asked``, or has that id."""
    called = {name_of(say, one["name"]).lower(): one["id"] for one in now["keys"]}
    ids = {one["id"] for one in now["keys"]}
    return asked if asked in ids else called.get(asked.lower())


def _listed(say: Any, now: dict[str, Any]) -> UserCommandResult:
    lines = [say("Keys of {provider}, in their order:", provider=now["provider"])]
    options = [
        {
            "value": f"{WORD} {_FOLLOW}",
            "label": say("In the order of Settings"),
            "selected": now["whose"] != "here",
        }
    ]
    for one in now["keys"]:
        name = name_of(say, one["name"])
        state = say(STATES[one["state"]["kind"]]) if one["state"] else ""
        state = say("in use") if one["used"] else state
        mark = " *" if one["id"] == now["wanted"] else ""
        lines.append(f"  {name:<28} {state}{mark}".rstrip())
        options.append(
            {
                "value": f"{WORD} {one['id']}",
                "label": " · ".join(filter(None, (name, state))),
                "selected": bool(mark) and now["whose"] == "here",
            }
        )
    lines += ["", say("Choose: /model key <name>, or default to follow Settings")]
    current = next(one["value"] for one in options if one["selected"])
    select = ui_select(say("Key"), options, current=current, action="model")
    return UserCommandResult(output="\n".join(lines), data=select)


__all__ = ["STATES", "WORD", "name_of", "run"]
