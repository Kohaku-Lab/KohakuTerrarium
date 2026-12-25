"""One place of a bot in a chat app: how much of the conversation is there, who is heard."""

from typing import TYPE_CHECKING, Any

from kohakutui.ui import Picker, Prompt

from kohakuterrarium.studio.gems.words import problem
from kohakuterrarium.terminal.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

MINE, GROUP = "mine", "group"
KINDS = {
    MINE: "Only for me: the whole conversation appears here",
    GROUP: "A group: only what it says there",
}


def place_text(place: dict[str, Any], app: dict[str, Any] | None) -> str:
    """Where it is and who is heard, or what is wrong there."""
    parts = [place["where"]] if place["where"] != place["address"] else []
    if place["problem"]:
        parts.append(problem(place["problem"], app).replace("**", ""))
    parts.append(say(KINDS[place["kind"]]))
    if waits := place.get("waits"):
        parts.append(say("Waiting here to be sent: {count}.", count=waits["count"]))
    if place["passers_by"]:
        names = ", ".join(place["passers_by"].values())
        parts.append(say("wrote there and is not heard: {names}", names=names))
    return " · ".join(filter(None, parts))


async def look_after(shell: "KtuiShell", place: dict[str, Any], at: str) -> None:
    """What can be set for the place at ``at``, until it is closed."""
    kt, last = shell.kt, ""
    while True:
        rows = _rows(place)
        for row in rows:
            row["current"] = row["value"] == last
        picked = await shell.panel(Picker(items=rows, title=place["address"]))
        last = str(picked or "")
        verb, _, who = last.partition(":")
        people = dict(place["people"])
        match verb:
            case "kind":
                kind = await _kind(shell, place)
                change = {"kind": kind} if kind else None
            case "everybody" | "shows_typing":
                change = {verb: not place[verb]}
            case "hear":
                change = {"people": {**people, who: place["passers_by"][who]}}
            case "unhear":
                del people[who]
                change = {"people": people}
            case "collect":
                seconds = await _seconds(shell, place["collect_seconds"])
                change = None if seconds is None else {"collect_seconds": seconds}
            case "remove":
                await kt.delete(at)
                return
            case _:
                return
        if change is not None:
            place = await kt.patch(at, change)


async def _kind(shell: "KtuiShell", place: dict[str, Any]) -> str:
    rows = [
        {"label": say(about), "value": kind, "current": kind == place["kind"]}
        for kind, about in KINDS.items()
    ]
    title = f"{place['address']} · {say('What appears here')}"
    return str(await shell.panel(Picker(items=rows, title=title)) or "")


async def _seconds(shell: "KtuiShell", now: float) -> float | None:
    question = say("Seconds it waits for more words before it answers")
    said = await shell.panel(Prompt(question=question, value=f"{now:g}", marked=True))
    if said is None:
        return None
    try:
        return max(0.0, float(str(said).strip()))
    except ValueError:
        shell.app.notify(say("needs a number"), "error")
        return None


def _rows(place: dict[str, Any]) -> list[dict[str, Any]]:
    def switch(name: str, label: str) -> dict[str, Any]:
        on = say("on" if place[name] else "off")
        return {"value": name, "label": say(label), "detail": on}

    kind = say(KINDS[place["kind"]])
    rows = [{"value": "kind", "label": say("What appears here"), "detail": kind}]
    if place["kind"] == GROUP:
        rows.append(switch("everybody", "Listen to everybody here"))
        if not place["everybody"]:
            rows += [
                {
                    "value": f"hear:{who}",
                    "label": say("Listen to {name} too", name=name),
                }
                for who, name in place["passers_by"].items()
            ]
            rows += [
                {
                    "value": f"unhear:{who}",
                    "label": say("Stop listening to {name}", name=name),
                }
                for who, name in place["people"].items()
            ]
    collect = f"{place['collect_seconds']:g} s"
    waits = say("Wait for more before it answers")
    return [
        *rows,
        {"value": "collect", "label": waits, "detail": collect},
        switch("shows_typing", "Show that it is typing"),
        {
            "value": "remove",
            "label": say("Remove {place}", place=place["address"]),
        },
    ]


__all__ = ["look_after", "place_text"]
