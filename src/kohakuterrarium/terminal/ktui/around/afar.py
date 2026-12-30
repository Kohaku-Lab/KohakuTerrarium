"""Computers of another network (``/machines``): the way in for them, the line that brings
one, the number to compare, and taking one away for good."""

import asyncio
from collections.abc import Collection
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Confirm, Picker

from kohakuterrarium.terminal.ktui.around.reading import read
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


CLOSE_ONE = (
    "Close {machine}",
    "the computers that come in by it are away until it opens again",
    "Closed {machine}",
)


def lines_of(side: dict[str, Any]) -> list[str]:
    """What is told of its addresses."""
    lines = []
    for one in side.get("openings", ()):
        if one["address"]:
            address = f"`{one['address']}`"
            lines += ["", say("Open for other networks at {address}", address=address)]
    return lines


def paired_names(side: dict[str, Any]) -> list[str]:
    """The paired machines, which are in the list of machines also when they are off."""
    return [one["name"] for one in side.get("machines", ())]


def ways_of(side: dict[str, Any], besides: Collection[str] = ()) -> list[tuple]:
    """What can be done: the method, the path, the machine or address and the words, and
    what is sent, if anything. The machines with the pairings ``besides`` are taken away
    in another way."""
    found = [
        ("delete", f"{MACHINES}/{one['id']}", one["name"], REMOVE)
        for one in side.get("machines", ())
        if one["id"] not in besides
    ]
    active = _active(side)
    words = CLOSE_ONE if len(active) > 1 else CLOSE
    for one in active:
        name = one["address"] or say(WAYS.get(one["way"], one["way"]))
        found.append(("post", f"{MACHINES}/close", name, words, {"way": one["way"]}))
    return found


def _active(side: dict[str, Any]) -> list[dict[str, Any]]:
    """The addresses that are open or on their way."""
    return [one for one in side.get("openings", ()) if one["state"] != "closed"]


async def _open(shell: "KtuiShell") -> bool:
    """Lets a way that is still closed be chosen, and whether it is open then."""
    kt = shell.kt
    way = await _chosen(shell, await kt.get(REMOTE))
    if way is None:
        return False
    command = f"`kt serve tunnel --way {way['id'].replace('_', '-')} --machines`"
    if way["missing"] or way["download"]:
        await _on_the_page(shell, say(SET_UP, command=command))
        return False
    await kt.post(f"{MACHINES}/open", {"way": way["id"]})

    def state(side: dict[str, Any]) -> str:
        found = (o["state"] for o in side["openings"] if o["way"] == way["id"])
        return next(found, "closed")

    if await _until(shell, say(OPENS), {}, lambda side: state(side) != "opening"):
        return False
    if state((await kt.get(REMOTE))["machines"]) == "open":
        return True
    await _on_the_page(shell, say(FAILED, command=command))
    return False


async def add_from_afar(shell: "KtuiShell") -> None:
    """Opens a way if none is open, and shows the line until somebody is in."""
    kt = shell.kt
    status = await kt.get(REMOTE)
    if status["machines"]["state"] != "open" and not await _open(shell):
        return
    # A way shows a code by itself when it has just opened.
    if (await kt.get(REMOTE))["machines"]["code"] is None:
        await kt.post(f"{MACHINES}/code", {})
    while True:
        status = await kt.get(REMOTE)
        code = status["machines"]["code"]
        if code is None:
            break
        keys = {"y": "copy"}
        if _closed_ways(status):
            keys["o"] = "open another address"
        # Any of them will do; the address opened last comes first.
        lines = "\n".join(one["command"] for one in code["links"])
        text = f"{say(HOW)}\n\n```\n{lines}\n```"
        match await _until(shell, text, keys, _has_no_code):
            case "y":
                shell.app.copy(code["command"])
                shell.app.notify(say("Command copied"), "success")
            case "o":
                await _open(shell)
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


def _closed_ways(status: dict[str, Any]) -> list[dict[str, Any]]:
    """The ways that can still be opened for machines."""
    active = {one["way"] for one in _active(status["machines"])}
    serve = [way for way in status["ways"] if "machines" in way["serves"]]
    return [way for way in serve if way["id"] not in active]


async def _chosen(shell: "KtuiShell", status: dict[str, Any]) -> dict[str, Any] | None:
    ways = _closed_ways(status)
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


def _has_no_code(side: dict[str, Any]) -> bool:
    return side["code"] is None


__all__ = [
    "add_from_afar",
    "lines_of",
    "offer_new_code",
    "paired_names",
    "side_of",
    "ways_of",
]
