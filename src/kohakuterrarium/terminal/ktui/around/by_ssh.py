"""Servers that become machines over the user's SSH (``/machines``): adding one, how each
stands, and taking one away with what KT put there."""

import asyncio
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Picker, Prompt

from kohakuterrarium.hypha.words import MEETS
from kohakuterrarium.machines.by_ssh.words import STEPS
from kohakuterrarium.terminal.ktui.around.reading import read
from kohakuterrarium.terminal.ktui.format import literal
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.words import said_by_server, say
from kohakuterrarium.utils.wording.signs import signs_shown

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

SSH = "/api/lab/ssh"
LOOKS_EVERY = 0.5
# It sends what is missing here first, and then its work ends.
REMOVE_S = 300
TITLE = "A server over SSH"
ASKS = "Server: user@server, or a name of your SSH config"
GOES_ON = "KT goes on with it when you close this."
READY = "{machine} is a machine of this KT now"
PARTED = "You disconnected it. Change one connects it again."
REMOVE = (
    "Remove {machine} and KT there",
    "its work ends, and what KT put at the server is deleted; its conversations stay here",
    "Removed {machine}",
)


async def servers_of(shell: "KtuiShell") -> list[dict[str, Any]] | None:
    """The servers and how each stands; None for an account that has no say in them."""
    try:
        return (await shell.kt.get(SSH))["servers"]
    except RemoteError as exc:
        if exc.status not in (401, 403, 404):
            raise
        return None


def lines_of_servers(servers: list[dict[str, Any]]) -> list[str]:
    """What is told of those that are not machines yet, or not reached."""
    lines = []
    for one in servers:
        if one["state"] in ("connected", "off"):
            continue
        said = _step(one["step"]) if one["step"] else _why(one["reason"])
        lines.append(f"- **{literal(one['name'])}** (SSH): {said}")
    return ["", *lines] if lines else []


def ways_of_servers(servers: list[dict[str, Any]]) -> list[tuple]:
    """Taking each away, as :func:`~.afar.ways_of` has it."""
    return [
        ("post", f"{SSH}/{one['id']}/remove", one["name"], REMOVE, {"there": True})
        for one in servers
    ]


async def remove_server(shell: "KtuiShell", path: str, body: dict[str, Any]) -> Any:
    """Takes a server away. When not everything written there came over, asks before that
    is lost; None when the user keeps it."""
    try:
        return await shell.kt.post(path, body, REMOVE_S)
    except RemoteError as exc:
        if exc.status != 409:
            raise
        items = [
            {"label": say("Keep it"), "value": ""},
            {"label": say("Delete it and lose that"), "value": "yes"},
        ]
        if not await shell.panel(Picker(items=items, title=str(exc))):
            return None
    return await shell.kt.post(path, {**body, "anyway": True}, REMOVE_S)


async def add_by_ssh(shell: "KtuiShell", servers: list[dict[str, Any]]) -> None:
    """Asks for a login and shows how it goes; one that waits for the user is offered."""
    waits = [one for one in servers if one["state"] in ("stopped", "again", "working")]
    if waits:
        items = [{"label": one["name"], "value": one["id"]} for one in waits]
        items.append({"label": f"+ {say('Another server')}", "value": ""})
        picked = await shell.panel(Picker(items=items, title=say(TITLE)))
        if picked is None:
            return
        if picked:
            await shell.kt.post(f"{SSH}/{picked}/again", {})
            await _follow(shell, picked)
            return
    text = await shell.panel(Prompt(question=say(ASKS), placeholder="user@server"))
    if not (text and str(text).strip()):
        return
    try:
        added = await shell.kt.post(SSH, {"text": str(text).strip()})
    except RemoteError as exc:
        shell.app.notify(signs_shown(str(exc)), "error", ttl=10)
        return
    await _follow(shell, added["id"])


async def _follow(shell: "KtuiShell", server_id: str) -> None:
    """Shows each step until it is a machine, or the user has to do something."""
    while True:
        now = await _one(shell, server_id)
        if now is None:
            return
        if now["state"] == "connected":
            shell.app.notify(say(READY, machine=now["name"]), "success")
            return
        if key := (now["reason"] or {}).get("key"):
            if not await _knows(shell, now, key):
                return
            continue
        if now["state"] == "working":
            text = f"{_step(now['step'])} …\n\n{say(GOES_ON)}"
            if await _until_other(shell, server_id, now, text) is not None:
                return
            continue
        text = _why(now["reason"]) if now["reason"] else say(PARTED)
        if do := (now["reason"] or {}).get("do"):
            text += f"\n\n    {do}"
        keys = {"r": "try again"}
        pressed = await _until_other(shell, server_id, now, text, keys)
        if pressed is None:
            continue
        if pressed != "r":
            return
        await shell.kt.post(f"{SSH}/{server_id}/again", {})
        await asyncio.sleep(LOOKS_EVERY)


async def _until_other(
    shell: "KtuiShell",
    server_id: str,
    now: dict[str, Any],
    text: str,
    keys: dict[str, str] | None = None,
) -> str | None:
    """Shows ``text`` until the server stands otherwise, then None; else what the user
    pressed of ``keys``, or "" when they closed it."""

    async def looks() -> None:
        while (one := await _one(shell, server_id)) is not None and (
            (one["state"], one["step"]) == (now["state"], now["step"])
        ):
            await asyncio.sleep(LOOKS_EVERY)

    waits = asyncio.create_task(looks())
    panel = asyncio.create_task(read(shell, say(TITLE), text, keys))
    try:
        await asyncio.wait({waits, panel}, return_when=asyncio.FIRST_COMPLETED)
        return None if waits.done() else panel.result()
    finally:
        for one in (waits, panel):
            one.cancel()
        await asyncio.gather(waits, panel, return_exceptions=True)


async def _one(shell: "KtuiShell", server_id: str) -> dict[str, Any] | None:
    servers = (await shell.kt.get(SSH))["servers"]
    return next((one for one in servers if one["id"] == server_id), None)


async def _knows(shell: "KtuiShell", one: dict[str, Any], key: str) -> bool:
    """Asks once whether a server that is new to this computer is the right one."""
    items = [
        {"label": say("It is this server"), "detail": signs_shown(key), "value": key},
        {"label": say("Not now"), "value": ""},
    ]
    host = signs_shown(one["reason"].get("host") or one["text"])
    if not await shell.panel(Picker(items=items, title=say(MEETS, host=host))):
        return False
    await shell.kt.post(f"{SSH}/{one['id']}/key", {"key": key})
    await asyncio.sleep(LOOKS_EVERY)
    return True


def _step(step: dict[str, Any]) -> str:
    facts = {name: signs_shown(str(value)) for name, value in step.items()}
    return literal(say(STEPS[facts.pop("name")], **facts).strip())


def _why(reason: dict[str, Any]) -> str:
    said = signs_shown(said_by_server(reason["message"]))
    if detail := reason.get("detail"):
        said = f"{said} ({signs_shown(detail)})"
    return literal(said)


__all__ = [
    "add_by_ssh",
    "lines_of_servers",
    "remove_server",
    "servers_of",
    "ways_of_servers",
]
