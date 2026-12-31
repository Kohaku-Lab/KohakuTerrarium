"""The requests an outside agent makes through its seat."""

from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.external.again import LOOK_BACK, told_again
from kohakuterrarium.external.hearing import WAIT_AT_MOST
from kohakuterrarium.external.types import is_guest
from kohakuterrarium.terrarium.channels.lifecycle import unwire_creature
from kohakuterrarium.terrarium.creature.naming import graph_members
from kohakuterrarium.terrarium.creature.ops import wire_creature_on_engine
from kohakuterrarium.terrarium.guest.record import next_messages
from kohakuterrarium.terrarium.guest.seat import give_up, hear_channels, record_of
from kohakuterrarium.terrarium.guest.talk import (
    ask_user,
    find_channel,
    find_creature,
    may_join,
    send,
)

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.creature.host import Creature
    from kohakuterrarium.terrarium.engine.engine import Terrarium

USER = "user"


def _is_offered(tool: str) -> bool:
    """Whether a guest may run ``tool``: what changes the group, not messages."""
    return tool.startswith("group_") and tool != "group_send"


async def _who(engine: "Terrarium", guest: "Creature", body: dict) -> dict[str, Any]:
    graph = engine.get_graph(guest.graph_id)
    return {
        "you": {
            "name": guest.name,
            "privileged": guest.is_privileged,
            "session": guest.graph_id,
        },
        "creatures": [
            _describe(c)
            for c in graph_members(engine, guest.graph_id)
            if c is not guest
        ],
        "channels": [
            {
                "name": info.name,
                "description": info.description,
                "listening": info.name in guest.listen_channels,
            }
            for info in graph.channels.values()
        ],
    }


def _describe(creature: "Creature") -> dict[str, Any]:
    if not creature.is_running:
        state = "stopped"
    elif is_guest(creature):
        state = "waiting" if creature.agent.presence()["waiting"] else "outside"
    elif creature.status == "busy":
        state = "working"
    else:
        state = "idle"
    return {
        "name": creature.name,
        "config": creature.config_name,
        "privileged": creature.is_privileged,
        "guest": is_guest(creature),
        "state": state,
    }


async def _send(engine: "Terrarium", guest: "Creature", body: dict) -> dict[str, Any]:
    to, text = str(body.get("to") or ""), str(body.get("text") or "")
    sent = await send(
        engine,
        guest,
        to,
        text,
        ask=bool(body.get("ask")),
        reply_to=str(body.get("reply_to") or ""),
    )
    guest.agent.did("wrote", sent.get("to") or to, text)
    return sent


async def _ask_user(
    engine: "Terrarium", guest: "Creature", body: dict
) -> dict[str, Any]:
    asked = await ask_user(guest, body)
    if title := str(body.get("title") or ""):
        guest.agent.did("asked", USER, title)
    return asked


async def _wait(engine: "Terrarium", guest: "Creature", body: dict) -> dict[str, Any]:
    cursor = body.get("cursor")
    if not isinstance(cursor, dict):
        raise InvalidRequestError("wait needs the point to read from.")
    timeout = min(float(body.get("timeout") or 0.0), WAIT_AT_MOST)
    messages, cursor = await next_messages(
        record_of(guest),
        cursor,
        timeout,
        lambda: engine._creatures.get(guest.creature_id) is guest,
        name=str(body.get("name") or ""),
        stays=bool(body.get("stays")),
        peek=bool(body.get("peek")),
    )
    return {"messages": messages, "cursor": cursor}


async def _hang_up(engine: "Terrarium", guest: "Creature", body: dict) -> dict:
    """End the ``wait`` with this ``name``, whose client is gone."""
    guest.agent.hearing.hung_up(str(body["name"]))
    guest.agent.announce()
    return {}


async def _read(engine: "Terrarium", guest: "Creature", body: dict) -> dict[str, Any]:
    """What the guest heard and said; ``at`` is one ``#channel``, or whom it wrote with."""
    after, last = body.get("after"), body.get("last")
    part = {
        "after": None if after is None else float(after),
        "last": None if last is None else max(1, int(last)),
    }
    at, record = str(body.get("at") or "").removeprefix("@"), record_of(guest)
    if at.startswith("#"):
        channel = at[1:]
        find_channel(engine, guest, channel)
        if channel not in {*guest.listen_channels, *guest.send_channels}:
            may_join(engine, guest, channel)
        return {"messages": await record.history(**part, channel=channel)}
    if at in ("", USER):
        return {"messages": await record.history(**part, other=at)}
    try:
        name = find_creature(engine, guest, at).name
    except NotFoundError:
        # One that is gone; what it wrote is still there.
        if messages := await record.history(**part, other=at):
            return {"messages": messages}
        raise
    return {"messages": await record.history(**part, other=name)}


async def _again(engine: "Terrarium", guest: "Creature", body: dict) -> dict[str, Any]:
    return told_again(await record_of(guest).history(last=LOOK_BACK), body)


async def _file(engine: "Terrarium", guest: "Creature", body: dict) -> dict[str, Any]:
    """A part of a picture or file that a message names, for a guest on another computer."""
    try:
        at = int(body.get("at") or 0)
    except (TypeError, ValueError) as exc:
        raise InvalidRequestError(
            "`at` is the number of bytes to begin after."
        ) from exc
    return await record_of(guest).piece(str(body.get("file") or ""), at)


async def _listen(engine: "Terrarium", guest: "Creature", body: dict) -> dict[str, Any]:
    channel, on = str(body.get("channel") or ""), bool(body.get("on"))
    find_channel(engine, guest, channel)
    if on:
        may_join(engine, guest, channel)
        wire_creature_on_engine(
            engine, guest.graph_id, guest.creature_id, channel, "listen"
        )
    else:
        await unwire_creature(engine, guest.creature_id, channel, "listen")
    return {"channel": channel, "listening": on}


async def _tools(engine: "Terrarium", guest: "Creature", body: dict) -> dict[str, Any]:
    return {
        "tools": [
            {"name": t.name, "description": t.description, "parameters": t.parameters}
            for t in guest.agent.host.tools()
            if _is_offered(t.name)
        ]
    }


async def _call(engine: "Terrarium", guest: "Creature", body: dict) -> dict[str, Any]:
    args = body.get("args") or {}
    if not isinstance(args, dict):
        raise InvalidRequestError("The arguments of a tool are a JSON object.")
    tool = str(body.get("tool") or "")
    if not _is_offered(tool):
        raise NotFoundError(f"There is no tool {tool!r}. See `kt-link tools`.")
    _follow_folder(engine, guest)
    result = await guest.agent.host.execute_tool(tool, args)
    guest.agent.did("used", "", tool)
    return {"text": result.text, "failed": result.is_error}


def _follow_folder(engine: "Terrarium", guest: "Creature") -> None:
    """Work in the session's folder, also after the session moved to another one."""
    residents = engine.get_graph(guest.graph_id).resident_ids
    folder = engine.get_creature(residents[0]).build_pwd if residents else ""
    if folder and folder != guest.build_pwd and not guest.agent.is_processing:
        guest.agent.workspace.set(folder, persist=False)
        guest.build_pwd = folder


async def _leave(engine: "Terrarium", guest: "Creature", body: dict) -> dict[str, Any]:
    guest.agent.output_router.widgets.questions.cancel_all()
    await give_up(engine, guest)
    return {"left": True}


_Handler = Callable[["Terrarium", "Creature", dict], Awaitable[dict[str, Any]]]

GUEST_VERBS: dict[str, _Handler] = {
    "who": _who,
    "send": _send,
    "ask_user": _ask_user,
    "wait": _wait,
    "hang_up": _hang_up,
    "read": _read,
    "again": _again,
    "file": _file,
    "listen": _listen,
    "tools": _tools,
    "call": _call,
    "leave": _leave,
}


async def handle(
    engine: "Terrarium", guest: "Creature", verb: str, body: dict[str, Any]
) -> dict[str, Any]:
    """Run one request of a seated guest; it counts as contact."""
    handler = GUEST_VERBS.get(verb)
    if handler is None:
        raise InvalidRequestError(f"Unknown request {verb!r}.")
    guest.agent.seen()
    if verb != "leave":
        if not guest.is_running:
            await engine.start(guest)
        hear_channels(engine, guest)
    return await handler(engine, guest, body)
