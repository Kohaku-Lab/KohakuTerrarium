"""Computers of another network (``/machines``): the way in for them, the line that brings
one, the number to compare, and taking one away for good."""

import asyncio
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Confirm, Picker

from kohakuterrarium.terminal.ktui.around.reading import read
from kohakuterrarium.terminal.ktui.format import literal
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

REMOTE = "/api/remote-access"
MACHINES = f"{REMOTE}/machines"
LOOKS_EVERY = 1.0
TITLE = "From another network"
WAYS = {
    "cloudflare_quick": "Temporary Cloudflare address (experimental)",
    "cloudflare_fixed": "Your own domain at Cloudflare",
    "ngrok": "ngrok",
}
HOW = (
    "Run this in the terminal of the other computer. KT has to be installed there. Then "
    "both show a number to compare."
)
OPENS = "The address is being opened, which takes up to a minute."
SET_UP = "This way has to be set up once on the page, or with: {command}"
FAILED = "It did not open. What is in the way is told on the page, and by: {command}"
MEANS = (
    "{name} asks to join and must show {number}. Your creatures can then run there, with "
    "their conversations and the model logins they need."
)
KNOWS_CODE = (
    "{name} also joined with the pass code of your home network once, and can still come "
    "in with it there. A new pass code ends that; machines that are connected stay."
)
REMOVE = (
    "Remove {machine} for good",
    "its connection ends, and it cannot come back without a new code",
    "Removed {machine}",
)
CLOSE = (
    "Let nobody in from other networks",
    "the paired computers are away until it opens again",
    "Closed for other networks",
)


async def side_of(shell: "KtuiShell") -> dict[str, Any]:
    """How the way for computers of other networks stands; nothing for an account that
    has no say in it."""
    try:
        status = await shell.kt.get(REMOTE)
    except RemoteError as exc:
        if exc.status not in (401, 403, 404):
            raise
        return {}
    return status.get("machines") or {}


def lines_of(side: dict[str, Any]) -> list[str]:
    """What is told of that way and of who may come in by it."""
    lines = []
    if side.get("address"):
        address = f"`{side['address']}`"
        lines += ["", say("Open for other networks at {address}", address=address)]
    here = {True: "connected", False: "away"}
    paired = [
        f"{literal(one['name'])} ({say(here[one['connected']])})"
        for one in side.get("machines", ())
    ]
    if paired:
        lines += ["", say("Paired: {machines}", machines=", ".join(paired))]
    return lines


def ways_of(
    side: dict[str, Any],
) -> list[tuple[str, str, str, tuple[str, str, str]]]:
    """What can be done: the method, the path, the machine and the words."""
    found = [
        ("delete", f"{MACHINES}/{one['id']}", one["name"], REMOVE)
        for one in side.get("machines", ())
    ]
    if side.get("state", "closed") != "closed":
        found.append(("post", f"{MACHINES}/close", "", CLOSE))
    return found


async def add_from_afar(shell: "KtuiShell") -> None:
    """Opens the way if it is not open, and shows the line until somebody is in."""
    kt = shell.kt
    status = await kt.get(REMOTE)
    if status["machines"]["state"] != "open":
        way = await _chosen(shell, status)
        if way is None:
            return
        command = f"`kt serve tunnel {way['id'].replace('_', '-')} --machines`"
        if way["missing"] or way["download"]:
            await _on_the_page(shell, say(SET_UP, command=command))
            return
        await kt.post(f"{MACHINES}/open", {"way": way["id"]})
        if await _until(shell, say(OPENS), {}, _is_settled) != "":
            return
        if (await kt.get(REMOTE))["machines"]["state"] != "open":
            await _on_the_page(shell, say(FAILED, command=command))
            return
    # The way shows a code by itself when it has just opened.
    if (await kt.get(REMOTE))["machines"]["code"] is None:
        await kt.post(f"{MACHINES}/code", {})
    while True:
        code = (await kt.get(REMOTE))["machines"]["code"]
        if code is None:
            break
        line = code["command"]
        text = f"{say(HOW)}\n\n```\n{line}\n```"
        match await _until(shell, text, {"y": "copy"}, _has_no_code):
            case "y":
                shell.app.copy(line)
                shell.app.notify(say("Command copied"), "success")
            case "":
                break
            case _:
                return
    await _answer(shell)


async def offer_new_code(shell: "KtuiShell", machine: dict[str, Any]) -> None:
    """For a computer that was removed and still knows the pass code."""
    text = say(KNOWS_CODE, name=machine["name"])
    keys = {"n": "make a new pass code"}
    if await read(shell, say(TITLE), text, keys) != "n":
        return
    whose = f"?account={machine['account']}" if machine["account"] is not None else ""
    await shell.kt.post(f"/api/lab/pairing-tokens/rotate{whose}")
    shell.app.notify(say("New pass code made"), "success")


async def _on_the_page(shell: "KtuiShell", text: str) -> None:
    if await read(shell, say(TITLE), text, {"b": "more on the page"}) == "b":
        await shell.kt.open_page("settings/sites/machines-afar")


async def _chosen(shell: "KtuiShell", status: dict[str, Any]) -> dict[str, Any] | None:
    ways = [way for way in status["ways"] if "machines" in way["serves"]]
    items = [
        {"label": say(WAYS.get(way["id"], way["id"])), "value": way["id"]}
        for way in ways
    ]
    picked = await shell.panel(Picker(items=items, title=say(TITLE)))
    return next((way for way in ways if way["id"] == picked), None)


async def _answer(shell: "KtuiShell") -> None:
    """Asks about the computer that brought the code."""
    status = await shell.kt.get(REMOTE)
    request, before = status["request"], _connected(status["machines"])
    if not request or not request["machine"]:
        return
    name, number = request["device"], request["number"]
    question = say(MEANS, name=name, number=number)
    allow = await shell.panel(
        Confirm(question=question, yes=say("Same number, allow"), no=say("Refuse"))
    )
    if allow is None:
        return
    await shell.kt.post(f"{REMOTE}/requests/{request['id']}", {"allow": bool(allow)})
    if allow:
        joins = say("{machine} joins now", machine=name)
        await _until(shell, joins, {}, lambda side: _connected(side) - before)


async def _until(shell: "KtuiShell", text: str, keys: dict[str, str], done: Any) -> str:
    """Shows ``text`` until ``done`` says so, which gives ""; else the key that was
    pressed, "esc" for a panel that was closed."""
    waits = asyncio.create_task(_wait(shell, done))
    panel = asyncio.create_task(read(shell, say(TITLE), text, keys))
    try:
        await asyncio.wait({waits, panel}, return_when=asyncio.FIRST_COMPLETED)
        return "" if waits.done() else panel.result() or "esc"
    finally:
        for one in (waits, panel):
            one.cancel()
        await asyncio.gather(waits, panel, return_exceptions=True)


async def _wait(shell: "KtuiShell", done: Any) -> None:
    while not done((await shell.kt.get(REMOTE))["machines"]):
        await asyncio.sleep(LOOKS_EVERY)


def _connected(side: dict[str, Any]) -> set[str]:
    return {one["id"] for one in side["machines"] if one["connected"]}


def _is_settled(side: dict[str, Any]) -> bool:
    return side["state"] in ("open", "waiting", "closed")


def _has_no_code(side: dict[str, Any]) -> bool:
    return side["code"] is None


__all__ = ["add_from_afar", "lines_of", "offer_new_code", "side_of", "ways_of"]
