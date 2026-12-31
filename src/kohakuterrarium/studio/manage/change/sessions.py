"""Changes of a session as a whole, and of the turn a creature is in."""

import asyncio
import json
from collections.abc import Awaitable, Callable
from difflib import get_close_matches
from typing import Any

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.modules.trigger.when import is_happening
from kohakuterrarium.studio.manage.change.subject import Action, Subject
from kohakuterrarium.studio.manage.clock import next_at
from kohakuterrarium.studio.manage.unattended import GATE
from kohakuterrarium.studio.persistence.resume.rest import wait_for_the_rest
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError

# Options of the gate that say what it asks about.
_ASKED_ABOUT = ("gated_tools", "allowlist", "skip_unchanging")
# So long a machine has to send what a session that stopped there said and asked last.
SAVED_SECONDS = 10.0


async def interrupt(service: Any, subject: Subject, args: dict[str, Any]) -> str:
    await service.interrupt(subject.creature_id, by_user=False)
    return f"{subject.creature} has stopped its turn and can be written to."


async def stop(service: Any, subject: Subject, args: dict[str, Any]) -> str:
    waiting = await _saved_here(service, subject.session_id, lifecycle.stop_session)
    if waiting:
        return _later(subject, waiting, "stops")
    return f"{subject.session} is saved and no longer runs. A message brings it back."


async def end(service: Any, subject: Subject, args: dict[str, Any]) -> str:
    waiting = await _saved_here(service, subject.session_id, lifecycle.end_session)
    if waiting:
        return _later(subject, waiting, "ends")
    return f"{subject.session} is finished and stays in the history."


async def _saved_here(
    service: Any,
    session_id: str,
    stop: Callable[[Any, str], Awaitable[list[dict[str, str]]]],
) -> list[dict[str, str]]:
    """What ``stop`` returns, once the copies on this computer have what was asked last:
    who asked for the stop looks there next."""
    copies = lifecycle.files_elsewhere(service, session_id)
    waiting = await stop(service, session_id)
    rests = (wait_for_the_rest(service, copy, SAVED_SECONDS) for copy in copies)
    await asyncio.gather(*rests)
    return waiting


def _later(subject: Subject, waiting: list[dict[str, str]], what: str) -> str:
    machines = " and ".join(sorted({one["machine"] for one in waiting}))
    return (
        f"{subject.session} {what} on {machines} once that is back; it is away now. "
        "Whatever of it is on other machines has stopped."
    )


async def rename(service: Any, subject: Subject, args: dict[str, Any]) -> str:
    session = await lifecycle.rename_session(service, subject.session_id, args["name"])
    return f'{subject.session} is now called "{session.name}".'


async def model(service: Any, subject: Subject, args: dict[str, Any]) -> str:
    await service.switch_model(subject.creature_id, args["model"])
    was = args.get("was")
    if not was:
        return f"{subject.creature} now uses {args['model']}."
    back = _call(subject, "model", {"model": was})
    return f"{subject.creature} now uses {args['model']}, before {was}. Back: {back}"


async def switch(service: Any, subject: Subject, args: dict[str, Any]) -> str:
    """Turn a tool, plugin, sub-agent or MCP server of one running creature on or off."""
    name, on = args["name"], args["on"]
    there = await service.list_modules(subject.creature_id)
    module = next((one for one in there if one["name"] == name), None)
    if module is None:
        near = get_close_matches(name, [one["name"] for one in there], 4, 0.4)
        hint = f"; near it: {', '.join(near)}" if near else ""
        raise NotFoundError(
            f"{subject.creature} has no tool, plugin, sub-agent or MCP server called "
            f"{name!r}{hint}"
        )
    kind = module["type"]
    asking = kind == "plugin" and name == GATE and on
    if asking and not any(module["options"].get(key) for key in _ASKED_ABOUT):
        # Like the gate of a new session.
        await service.set_module_options(
            subject.creature_id, kind, name, {"skip_unchanging": True}
        )
    await service.toggle_module(subject.creature_id, kind, name, on)
    back = _call(subject, "switch", {"name": name, "on": not on})
    does = (
        (
            " It asks the user before it changes something; tell it like that, for nobody "
            "knows a permgate."
        )
        if asking
        else ""
    )
    return f"{name} of {subject.creature} is {'on' if on else 'off'} now.{does} Back: {back}"


async def times(service: Any, subject: Subject, args: dict[str, Any]) -> str:
    """Set a time or a happening by which a creature wakes, or take one from it."""
    who = {"creature_id": subject.creature_id}
    gone = args.get("remove")
    setting = "set_happening" if is_happening(args.get("when", {})) else "set_time"
    operation = f"creatures.{'drop_time' if gone else setting}"
    more = {"name": gone} if gone else args
    try:
        row = await service.node_call(
            operation, {**who, **more}, creature=subject.creature_id
        )
    except NodeOperationError as exc:
        raise InvalidRequestError(
            f"The KT on the machine of {subject.creature} cannot set this yet; it has "
            "to be updated first"
        ) from exc
    if gone:
        return f"{subject.creature} no longer wakes {row['when']}."
    back = _call(subject, "times", {"remove": row["id"]})
    return (
        f"{subject.creature} wakes {row['when']} by itself now{next_at(row['at'])}. "
        f"It does so as long as {subject.session} runs: while that is stopped, and after "
        f"KT was closed until somebody opens it again, it does not wake. Back: {back}"
    )


def _call(subject: Subject, action: str, args: dict[str, Any]) -> str:
    """The call that takes a change back."""
    at = f"{subject.session}/{subject.creature}"
    given = json.dumps(args, ensure_ascii=False)
    return f"kt_change(action={action!r}, at={at!r}, args={given})"


ACTIONS: dict[str, Action] = {
    "interrupt": interrupt,
    "stop": stop,
    "end": end,
    "rename": rename,
    "model": model,
    "switch": switch,
    "times": times,
}

__all__ = ["ACTIONS"]
