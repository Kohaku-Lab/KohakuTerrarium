"""A new Gems, and the settings of one: a list of what can be set, each with its value."""

import asyncio
import math
import re
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass
from itertools import count
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Picker, Prompt

from kohakuterrarium.builtins.command_words.trigger import time_text
from kohakuterrarium.llm.profiles.compaction.length import split_length
from kohakuterrarium.looks.own import look_names
from kohakuterrarium.modules.trigger.when import typed_form
from kohakuterrarium.studio.gems.talk.kinds import a_month
from kohakuterrarium.terminal.ktui.around.looks import choose_look
from kohakuterrarium.terminal.ktui.format import one_line
from kohakuterrarium.terminal.ktui.models.picker import ModelPicker
from kohakuterrarium.terminal.ktui.models.sources import source_for
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.terminal.select.select import enumerate_runnables
from kohakuterrarium.utils.timing.happenings import rules_in

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

GEMS = "/api/gems"
START = "start"
# The names a new one is offered, as the page offers them.
NAMES = ("Opal", "Jade", "Topaz", "Garnet", "Onyx", "Beryl", "Citrine", "Ruby")
RHYTHMS = {
    "patrol": ("Rounds", "Looks in at fixed times to see what you need."),
    "day": (
        "A day of its own",
        "Plans its day in the morning and closes it in the evening. In "
        "between it comes at times of its own.",
    ),
    "steady": (
        "One thing after another",
        "While your list has entries, it takes care of the next one within the hour.",
    ),
}
IDEAS = {
    "branch": "On a branch of its own",
    "in_place": "Directly in the project",
}
PLACES = {
    "windows.background": "Windows programs in the background",
    "macos.background": "Mac programs in the background",
    "linux.direct": "Second screen on this Linux",
    "linux.wsl": "Linux desktop in WSL",
    "linux.docker": "Linux desktop in Docker",
    "windows.seat": "Second Windows seat",
    "android": "Android phone",
}
# 0 is as long as the model can hold
LENGTHS = (200_000, 400_000, 600_000, 0)
_CLOCK = re.compile(r"(\d{1,2}):?(\d{2})?")
OTHER, NONE = "other", "none"
Values = dict[str, Any]


@dataclass(frozen=True)
class Item:
    """One thing that can be set: what it is called, what it is now, and asking for
    another value (None: left as it is)."""

    name: str
    label: str
    shown: Callable[["Desk", Values], str]
    ask: Callable[["Desk", Values], Awaitable[Values | None]]


class Desk:
    """What the questions of one Gems need of KT."""

    def __init__(self, shell: "KtuiShell", options: dict[str, Any]):
        self.shell = shell
        self.slots = {one["id"]: one["slots"] for one in options["rhythms"]}
        self.defaults: Values = options["defaults"]
        self.memory: str = options.get("memory", "")
        # what a month uses by rhythm, and the model that was told of
        self._month: dict[str, Any] | None = None
        self._asked: str | None = None

    async def learn_month(self, values: Values) -> None:
        """Asks what a month uses with the model of ``values``."""
        if values["model"] == self._asked:
            return
        self._asked, self._month = values["model"], None
        asked = {"model": values["model"], "gem": values.get("id", "")}
        with suppress(RemoteError):
            self._month = await self.shell.kt.get(f"{GEMS}/options/month", **asked)

    def month(self, rhythm: str, short: bool = False) -> str:
        """About what ``rhythm`` uses in a month; empty when that is not known."""
        return a_month(self._month, rhythm, say, short) if self._month else ""

    async def pick(self, title: str, rows: list[dict], **more: Any) -> Any:
        return await self.shell.panel(Picker(items=rows, title=title, **more))

    async def text(self, question: str, value: str) -> str | None:
        """What was typed; None when it was closed."""
        said = await self.shell.panel(
            Prompt(question=question, value=value, marked=True)
        )
        return None if said is None else str(said).strip()


async def new(shell: "KtuiShell") -> str:
    """Sets one up and starts it; its id, empty when it was left."""
    desk = await _desk(shell)
    taken = {gem["name"].casefold() for gem in await shell.kt.get(GEMS)}
    values: Values = {
        "name": free_name(taken),
        "purpose": "",
        "model": "",
        "creature": "",
        "look": "",
        "looks_after": [],
        "settings": {**desk.defaults, "rhythm": "day"},
    }
    last = START
    while True:
        first = {
            "label": say("Start"),
            "detail": say(
                "It says hello right away. You can change all of this later."
            ),
            "value": START,
        }
        title = say("A new Gems")
        await desk.learn_month(values)
        last = await _pick(desk, title, [first, *_rows(desk, values)], last)
        if not last:
            return ""
        if last != START:
            values = _merged(values, await BY_NAME[last].ask(desk, values) or {})
            continue
        try:
            made = await shell.kt.post(GEMS, values)
        except RemoteError as exc:
            shell.kt.refused(exc, "not started: {why}")
            continue
        shell.app.notify(say("{name} is waking up now.", name=made["name"]), "success")
        return made["id"]


async def month_of(shell: "KtuiShell", gem: dict[str, Any]) -> str:
    """About what ``gem`` uses in a month, in short; empty when that is not known."""
    desk = await _desk(shell)
    await desk.learn_month(gem)
    return desk.month(gem["settings"]["rhythm"], short=True)


async def change(shell: "KtuiShell", gem: dict[str, Any], at: str) -> None:
    """The settings of ``gem``; each is saved when it is changed."""
    desk, last = await _desk(shell), ""
    title = say("Settings of {name}", name=gem["name"])
    while True:
        await desk.learn_month(gem)
        if not (last := await _pick(desk, title, _rows(desk, gem), last)):
            return
        changed = await BY_NAME[last].ask(desk, gem)
        if not changed:
            continue
        try:
            gem = await shell.kt.patch(at, changed)
        except RemoteError as exc:
            shell.kt.refused(exc, "not saved: {why}")
            continue
        shell.app.notify(say("Holds from its next wake on."), "success")


def free_name(taken: set[str]) -> str:
    """The name of a gem that is not among ``taken``, which are in lower case."""
    rounds = (f"{name} {n}" if n > 1 else name for n in count(1) for name in NAMES)
    return next(name for name in rounds if name.casefold() not in taken)


async def _desk(shell: "KtuiShell") -> Desk:
    return Desk(shell, await shell.kt.get(f"{GEMS}/options"))


async def _pick(desk: Desk, title: str, rows: list[dict], last: str) -> str:
    for row in rows:
        row["current"] = row["value"] == last
    return str(await desk.pick(title, rows, max_visible=14) or "")


def _rows(desk: Desk, values: Values) -> list[dict]:
    return [
        {
            "label": say(item.label),
            "detail": one_line(item.shown(desk, values), 200),
            "value": item.name,
        }
        for item in ITEMS
        if item.name != "slots" or _slots(desk, values)
    ]


def _merged(values: Values, changed: Values) -> Values:
    settings = {**values["settings"], **changed.get("settings", {})}
    return {**values, **changed, "settings": settings}


# -- the questions -------------------------------------------------------


def _typed(
    name: str, question: str, empty: bool = False
) -> Callable[[Desk, Values], Awaitable]:
    async def ask(desk: Desk, values: Values) -> Values | None:
        said = await desk.text(say(question), values[name])
        return {name: said} if said or (empty and said is not None) else None

    return ask


async def _model(desk: Desk, values: Values) -> Values | None:
    """The default model, or one of its own."""
    now = values["model"]
    rows = [
        {"label": say("The default model"), "value": "", "current": not now},
        {"label": say("Another model…"), "detail": now or None, "value": OTHER},
    ]
    picked = await desk.pick(say("Model"), rows)
    if picked is None:
        return None
    if picked != OTHER:
        return {"model": ""}
    source = source_for(desk.shell.focused.agent)
    chosen = await ModelPicker(desk.shell, source, say("Model"), now).choose()
    if not chosen:
        return None
    # A context that is chosen with the model is the length of its conversation.
    model, length = await asyncio.to_thread(split_length, chosen)
    settings = {"settings": {"compact_at": length}} if length else {}
    return {"model": model, **settings}


async def _creature(desk: Desk, values: Values) -> Values | None:
    rows = [{"label": say("KT's own creature"), "value": ""}]
    rows += [
        {"label": one.name, "detail": one.description or None, "value": one.ref}
        for group in enumerate_runnables()
        for one in group.items()
        if one.kind == "creature" and one.ref.startswith("@")
    ]
    for row in rows:
        row["current"] = row["value"] == values["creature"]
    picked = await desk.pick(say("Made from"), rows, max_visible=10)
    return None if picked is None else {"creature": str(picked)}


async def _look(desk: Desk, values: Values) -> Values | None:
    look = await choose_look(desk.shell, values["look"], say("Look"), at_random=True)
    return None if look is None else {"look": look}


async def _rhythm(desk: Desk, values: Values) -> Values | None:
    now = values["settings"]["rhythm"]
    rows = [
        {
            "label": say(name),
            "detail": " · ".join(
                filter(None, (desk.month(rhythm, short=True), say(about)))
            ),
            "value": rhythm,
            "current": rhythm == now,
        }
        for rhythm, (name, about) in RHYTHMS.items()
    ]
    picked = await desk.pick(say("Rhythm"), rows)
    if not picked or picked == now:
        return None
    # chosen times belong to the rhythm they were chosen for
    return {"settings": {"rhythm": str(picked), "slots": []}}


async def _times(desk: Desk, values: Values) -> Values | None:
    now = " ".join(_slots(desk, values))
    question = say("When does it wake in any case? For example: 09:00 21:00")
    said = await desk.text(question, now)
    if said is None:
        return None
    times = [clock(one) for one in re.split(r"[\s,;，、]+", said) if one]
    if None in times:
        desk.shell.app.notify(say("Write times as 09:00."), "error")
        return None
    usual = desk.slots[values["settings"]["rhythm"]]
    slots = sorted(set(times))
    return {"settings": {"slots": [] if slots == list(usual) else slots}}


async def _happenings(desk: Desk, values: Values) -> Values | None:
    """What wakes it on a phone, typed as in a timed check, one behind the other."""
    now = "; ".join(map(typed_form, values["settings"]["wakes_on"]))
    question = say(
        "What wakes it on your phone? For example: when charging between 18:00-06:00; "
        "when tag desk"
    )
    said = await desk.text(question, now)
    if said is None:
        return None
    try:
        rules = rules_in(said)
    except ValueError:
        text = say(
            "Write it as: when charging, when unplugged, when tag desk or when "
            "arrived home."
        )
        desk.shell.app.notify(text, "error")
        return None
    return {"settings": {"wakes_on": rules}}


async def _folders(desk: Desk, values: Values) -> Values | None:
    """What it looks at first: projects KT knows, and any other folder."""
    known = (await desk.shell.kt.get("/api/projects"))["projects"]
    rows = {
        one["path"]: one.get("name") or one["path"]
        for one in known
        if not one.get("hidden") and (one.get("node") or "_host") == "_host"
    }
    now = values["looks_after"]
    rows |= {path: path for path in now if path not in rows}
    items = [
        {
            "label": name,
            "detail": path if path != name else None,
            "value": path,
            "checked": path in now,
        }
        for path, name in rows.items()
    ]
    items.append({"label": say("Another folder…"), "value": OTHER})
    title = say("Folders you care about most")
    picked = await desk.pick(title, items, multi=True, max_visible=10)
    if picked is None:
        return None
    chosen = [path for path in picked if path != OTHER]
    if OTHER in picked:
        path = await desk.text(say("The path of the folder"), "")
        chosen += [path] if path else []
    return {"looks_after": chosen}


async def _ideas(desk: Desk, values: Values) -> Values | None:
    now = values["settings"]["own_ideas"]
    rows = [
        {"label": say(name), "value": way, "current": way == now}
        for way, name in IDEAS.items()
    ]
    title = f"{say('Changes it thought of itself')} · {say(_IDEAS)}"
    picked = await desk.pick(title, rows)
    return {"settings": {"own_ideas": str(picked)}} if picked else None


async def _computer(desk: Desk, values: Values) -> Values | None:
    """None of its own, or one of the places that are ready here."""
    now = values["settings"]["computer"]
    try:
        found = (await desk.shell.kt.get("/api/settings/computer"))["known"]
    except RemoteError as exc:
        # Only who may change this computer reads what it has.
        desk.shell.kt.refused(exc, "not saved: {why}")
        return None
    ready = [one["id"] for one in found if one["status"] == "ready"]
    rows = [
        {"label": _place(one) if one else say("none"), "value": one or NONE}
        for one in ["", *dict.fromkeys([*ready, *filter(None, [now])])]
    ]
    for row in rows:
        row["current"] = row["value"] == (now or NONE)
    title = f"{say('A computer of its own')} · {say(_COMPUTER)}"
    picked = await desk.pick(title, rows)
    if not picked:
        return None
    return {"settings": {"computer": "" if picked == NONE else str(picked)}}


async def _length(desk: Desk, values: Values) -> Values | None:
    now = values["settings"]["compact_at"]
    rows = [
        {"label": _tokens(size), "value": str(size), "current": size == now}
        for size in _lengths(now)
    ]
    title = f"{say('Length of its conversation')} · {say(_LENGTH)}"
    picked = await desk.pick(title, rows)
    return {"settings": {"compact_at": int(picked)}} if picked else None


async def _quiet(desk: Desk, values: Values) -> Values | None:
    settings = values["settings"]
    question = say(
        "Quiet hours, for example 22:00 08:00. It goes on working, and results ring when "
        "they are over. Empty: none"
    )
    now = f"{settings['quiet_from']} {settings['quiet_to']}"
    said = await desk.text(question, "" if _has_no_quiet(settings) else now)
    if said is None:
        return None
    times = [clock(one) for one in re.findall(r"[\d:]+", said)] or ["00:00", "00:00"]
    if None in times or len(times) != 2:
        desk.shell.app.notify(say("Write two times, as 22:00 08:00."), "error")
        return None
    return {"settings": dict(zip(("quiet_from", "quiet_to"), times))}


def _switched(name: str) -> Callable[[Desk, Values], Awaitable]:
    async def ask(_desk: Desk, values: Values) -> Values:
        return {"settings": {name: not values["settings"][name]}}

    return ask


# -- how it is said ------------------------------------------------------


def clock(text: str) -> str | None:
    """``text`` as a time of day, ``9`` and ``900`` too; None when it is none."""
    text = text.strip()
    found = _CLOCK.fullmatch(text.zfill(4) if len(text) == 3 else text)
    if found is None:
        return None
    hour, minute = int(found[1]), int(found[2] or 0)
    return f"{hour:02d}:{minute:02d}" if hour < 24 and minute < 60 else None


def _rhythm_text(desk: Desk, values: Values) -> str:
    rhythm = values["settings"]["rhythm"]
    said = (say(RHYTHMS[rhythm][0]), desk.month(rhythm))
    return " · ".join(filter(None, said))


def _slots(desk: Desk, values: Values) -> list[str]:
    settings = values["settings"]
    return settings["slots"] or list(desk.slots.get(settings["rhythm"], ()))


def _lengths(now: int) -> list[int]:
    """What can be chosen, and the one set now, the shortest first."""
    return sorted({*LENGTHS, now}, key=lambda size: size or math.inf)


def _tokens(size: int) -> str:
    if not size:
        return say("As long as the model can hold")
    return say("Up to {size} tokens", size=_size(size))


def _size(tokens: int) -> str:
    if tokens >= 999_950:
        return f"{tokens / 1_000_000:.1f}M"
    return f"{tokens / 1000:g}K"


def _length_text(_desk: Desk, values: Values) -> str:
    """The length that is set, and the one it gets to with its model where that differs."""
    chosen, held = values["settings"]["compact_at"], values.get("length") or 0
    if not held or held == chosen:
        return _tokens(chosen)
    said = "{length} · {size} with its model now"
    return say(said, length=_tokens(chosen), size=_size(held))


def _place(place: str) -> str:
    return say(PLACES[place]) if place in PLACES else place


def _has_no_quiet(settings: Values) -> bool:
    return settings["quiet_from"] == settings["quiet_to"]


def _quiet_text(_desk: Desk, values: Values) -> str:
    settings = values["settings"]
    if _has_no_quiet(settings):
        return say("none")
    return f"{settings['quiet_from']}–{settings['quiet_to']}"


def _memory_text(desk: Desk, values: Values) -> str:
    said = say("on" if values["settings"]["remembers"] else "off")
    parts = [_MEMORY_USES, _MEMORY_NEEDS.get(desk.memory, "")]
    return " · ".join([said, *(say(part) for part in parts if part)])


def _on(name: str) -> Callable[[Desk, Values], str]:
    return lambda _, values: say("on" if values["settings"][name] else "off")


_MEMORY_USES = "uses tokens of its own whenever something new reaches it"
# What stands beside the switch while the package for it is not here.
_MEMORY_NEEDS = {
    "missing": "with the package kt-biome, which KT installs for it",
    "old": "begins once the package kt-biome is updated",
}
_IDEAS = "What you ask for, it changes directly."
_COMPUTER = "you make others ready on the page, in Settings > Computer and browser"
_LENGTH = "every wake reads it again, so a shorter one costs less"
_NO_FOLDERS = "none chosen; it sees everything all the same"

ITEMS = (
    Item("name", "Name", lambda _, v: v["name"], _typed("name", "Its name")),
    Item(
        "purpose",
        "What would you like it to help with?",
        lambda _, v: v["purpose"],
        _typed(
            "purpose",
            "What would you like it to help with? For example: remember what I "
            "promised, look after my projects",
            empty=True,
        ),
    ),
    Item("remembers", "Remember earlier things", _memory_text, _switched("remembers")),
    Item("model", "Model", lambda _, v: v["model"] or say("The default model"), _model),
    Item(
        "rhythm",
        "Rhythm",
        _rhythm_text,
        _rhythm,
    ),
    Item(
        "slots",
        "Fixed times",
        lambda desk, v: " ".join(_slots(desk, v)),
        _times,
    ),
    Item(
        "wakes_on",
        "What happens on your phone",
        lambda _, v: " · ".join(map(time_text, v["settings"]["wakes_on"]))
        or say("nothing there wakes it"),
        _happenings,
    ),
    Item(
        "looks_after",
        "Folders you care about most",
        lambda _, v: " · ".join(v["looks_after"]) or say(_NO_FOLDERS),
        _folders,
    ),
    Item(
        "own_ideas",
        "Changes it thought of itself",
        lambda _, v: say(IDEAS[v["settings"]["own_ideas"]]),
        _ideas,
    ),
    Item("browser", "A browser of its own", _on("browser"), _switched("browser")),
    Item(
        "computer",
        "A computer of its own",
        lambda _, v: _place(v["settings"]["computer"]) or say("none"),
        _computer,
    ),
    Item(
        "creature",
        "Made from",
        lambda _, v: v["creature"] or say("KT's own creature"),
        _creature,
    ),
    Item(
        "compact_at",
        "Length of its conversation",
        _length_text,
        _length,
    ),
    Item("quiet", "Quiet hours", _quiet_text, _quiet),
    Item(
        "app_notices",
        "Notifications from KT",
        _on("app_notices"),
        _switched("app_notices"),
    ),
    Item("stickers", "Stickers", _on("stickers"), _switched("stickers")),
    Item(
        "look",
        "Look",
        lambda _, v: look_names().get(v["look"], v["look"]) or say("At random"),
        _look,
    ),
)
BY_NAME = {item.name: item for item in ITEMS}

__all__ = ["change", "clock", "free_name", "new"]
