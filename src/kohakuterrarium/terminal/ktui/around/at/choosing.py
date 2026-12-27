"""The list "Where it works", a new place, and what comes of a choice."""

from typing import TYPE_CHECKING, Any

from kohakutui.ui import Picker

from kohakuterrarium.errors import KTError
from kohakuterrarium.hypha.errors import LineError, PlaceTextError
from kohakuterrarium.hypha.place import CALLED, CONTAINER, parse_place
from kohakuterrarium.hypha.words import MEETS
from kohakuterrarium.terminal.ktui.around.at.asking import AskPlaces
from kohakuterrarium.terminal.ktui.around.reading import read
from kohakuterrarium.terminal.ktui.format import literal
from kohakuterrarium.terminal.ktui.remote.absence import place_line, place_of
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.words import reason_of, said_by_server, say
from kohakuterrarium.utils.wording.signs import signs_shown

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import Entry, KtuiShell

# What a row of the list does; behind the ``:`` of the first the place, "" for its own computer.
PLACE, ADD, MAKE, PACKAGES, AGAIN = "at:", "add", "make", "packages", "again"
# How long a reason stays that takes a while to read.
REASON_S = 10


async def choose_place(shell: "KtuiShell", typed: str = "") -> None:
    """``/at`` lists the places; ``/at <place>`` goes to one at once."""
    entry = shell.focused
    if shell.is_busy(entry):
        shell.app.notify(say("wait until the creature is idle"), "info")
        return
    ask = AskPlaces(shell, entry)
    try:
        if typed:
            await _go(shell, entry, ask, typed)
            return
        choice = await _list(shell, entry, ask)
        kind, _, name = (choice or "").partition(":")
        match kind:
            case "at":
                await _go(shell, entry, ask, name)
            case "add":
                await _add(shell, entry, ask)
            case "make":
                await _make(shell, entry, ask)
            case "packages":
                now = place_of(entry.agent) or {}
                await ask.let_packages(not now.get("packages"))
                await _follow(shell, entry)
            case "again":
                now = place_of(entry.agent) or {}
                if (await _checked(shell, ask, now["base"]))["ok"]:
                    await _told(shell, await ask.again())
                else:
                    await _told(shell, now)
                await _follow(shell, entry)
    except (RemoteError, KTError, RuntimeError, OSError, ValueError) as exc:
        await _why(shell, exc)


async def _list(shell: "KtuiShell", entry: "Entry", ask: AskPlaces) -> str | None:
    now = place_of(entry.agent)
    at = now["base"] if now else ""
    places = await ask.listed()
    own = ask.home or say("this computer")
    items: list[dict[str, Any]] = [
        {"label": own, "value": PLACE, "current": now is None}
    ]
    for one in places:
        kind = {CONTAINER: say("container"), CALLED: say("connects by itself")}
        way = kind.get(one["kind"]) or one["base"].removeprefix("ssh://")
        # A machine that calls and is not in the list has no name but its text.
        called = one["name"] if "for_accounts" in one else one["text"]
        items.append(
            {
                "label": signs_shown(one["name"]),
                "detail": signs_shown(" · ".join(filter(None, (way, one["folder"])))),
                "value": PLACE + called,
                "current": one["base"] == at,
            }
        )
    if now and at not in {one["base"] for one in places}:
        value = PLACE + now["text"]
        items.append({"label": place_line(now), "value": value, "current": True})
    if now and now["state"] in ("lost", "again"):
        waits = now["state"] == "again"
        words = say("Try to connect now") if waits else say("Connect again")
        items.append({"label": words, "value": AGAIN})
    if names := (now or {}).get("undecided"):
        words = say("Tools of my packages: {names}", names=", ".join(names))
        does = "they run on this computer · enter turns them off"
        would = "off · enter lets them run on this computer"
        detail = say(does if now["packages"] else would)
        items.append({"label": words, "detail": detail, "value": PACKAGES})
    typed = say("type user@host:/folder")
    items.append(
        {
            "label": f"+ {say('Add a server or container')}",
            "detail": typed,
            "value": ADD,
        }
    )
    items.append(
        {
            "label": f"+ {say('New container')}",
            "detail": say("a Linux of its own on this computer"),
            "value": MAKE,
        }
    )
    return await shell.panel(Picker(items=items, title=say("Where it works")))


async def _add(shell: "KtuiShell", entry: "Entry", ask: AskPlaces) -> None:
    async def tried(values: dict[str, str]) -> dict[str, str]:
        text, name = values["text"].strip(), values["name"].strip()
        try:
            place = parse_place(text)
            told = await _checked(shell, ask, text)
            if not told["ok"]:
                return {"text": _reason(told["reason"])}
            folder = told["about"].get("folder")
            if folder and not folder["exists"]:
                return {
                    "text": say(
                        "there is no folder {path}", path=signs_shown(folder["path"])
                    )
                }
            await ask.save(text, name or place.target.rpartition("@")[2].split(".")[0])
        except (PlaceTextError, RemoteError, KTError, OSError) as exc:
            return {"text": signs_shown(reason_of(exc))}
        return {}

    fields = [
        {
            "name": "text",
            "label": say("Server"),
            "value": "",
            "hint": say("user@host:/folder, or container:NAME:/folder"),
        },
        {"name": "name", "label": say("Name"), "value": "", "hint": say("optional")},
    ]
    title = say("Add a server or container")
    values = await shell.forms.ask(title, fields, tried)
    if values is not None:
        await _go(shell, entry, ask, values["text"].strip())


async def _make(shell: "KtuiShell", entry: "Entry", ask: AskPlaces) -> None:
    wait = (
        "making the container; the first time its image is loaded, which takes minutes"
    )
    shell.app.notify(say(wait), "info", ttl=REASON_S)
    text = await ask.new_container()
    name = parse_place(text).target
    await ask.save(text, name, made_here=True)
    await _go(shell, entry, ask, name)


async def _checked(shell: "KtuiShell", ask: AskPlaces, text: str) -> dict[str, Any]:
    """Whether a place answers; the user is asked once about a server that is new."""
    told = await ask.check(text)
    reason = told.get("reason") or {}
    if not (key := reason.get("key")):
        return told
    items = [
        {"label": say("It is this server"), "detail": signs_shown(key), "value": key},
        {"label": say("Not now"), "value": ""},
    ]
    title = say(MEETS, host=signs_shown(reason["host"]))
    if not await shell.panel(Picker(items=items, title=title)):
        return told
    return await ask.know_host(text, key)


async def _go(shell: "KtuiShell", entry: "Entry", ask: AskPlaces, text: str) -> None:
    if text:
        shell.app.notify(say("connecting…"), "info")
        if not (told := await _checked(shell, ask, text))["ok"]:
            await _show(shell, told["reason"])
            return
    facts = await ask.work_at(text)
    await _follow(shell, entry)
    if facts is None:
        shell.app.notify(
            say("{name} works here again", name=entry.view.name), "success"
        )
        return
    said = say(
        "{name} works in {applied}", name=entry.view.name, applied=place_line(facts)
    )
    shell.app.notify(said, "success")
    if facts.get("undecided") and not facts["packages"]:
        off = "Tools of packages stay off there: {names}. /at lets them run on this computer."
        names = ", ".join(facts["undecided"])
        shell.app.notify(say(off, names=names), "info", ttl=REASON_S)


async def _follow(shell: "KtuiShell", entry: "Entry") -> None:
    """Show the creature as it stands now."""
    if (session := shell.kt.session) is not None:
        await session.refresh_creatures()
    shell.refresh()


async def _show(shell: "KtuiShell", reason: dict[str, Any]) -> None:
    """Say why there is no line, with the command that helps."""
    if reason.get("do"):
        await read(shell, say("Where it works"), _reason(reason))
    else:
        said = signs_shown(said_by_server(reason["message"]))
        shell.app.notify(said, "error", ttl=REASON_S)


async def _told(shell: "KtuiShell", facts: dict[str, Any]) -> None:
    if facts["state"] in ("lost", "again") and facts["reason"]:
        await read(shell, say("Where it works"), _reason(facts["reason"]))


async def _why(shell: "KtuiShell", error: BaseException) -> None:
    """Say why there is no line, with the command that helps."""
    reason = error.payload() if isinstance(error, LineError) else None
    if isinstance(error, RemoteError):
        reason = error.problem
    if reason and reason.get("message"):
        await _show(shell, reason)
    else:
        shell.app.notify(signs_shown(reason_of(error)), "error", ttl=REASON_S)


def _reason(reason: dict[str, Any]) -> str:
    said = signs_shown(said_by_server(reason["message"]))
    return f"{literal(said)}\n\n    {reason['do']}" if reason.get("do") else said


__all__ = ["choose_place"]
