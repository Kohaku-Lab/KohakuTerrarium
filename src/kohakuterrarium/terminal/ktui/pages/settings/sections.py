"""The sections of the Settings page: their order, what each is about, and how its value and
rows are read.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from kohakuterrarium.llm.profiles.resolve import get_default_model
from kohakuterrarium.terminal.ktui.models.book import Listed
from kohakuterrarium.terminal.ktui.models.items import (
    model_id,
    model_items,
    selector_of,
)
from kohakuterrarium.terminal.ktui.models.lists import ProviderList
from kohakuterrarium.terminal.ktui.models.offers import (
    AGAIN,
    READ_AGAIN,
    SAVED_AS,
    group_of,
    offer_items,
)
from kohakuterrarium.terminal.ktui.pages.settings.facts import (
    cost_rows,
    env_rows,
    package_rows,
)
from kohakuterrarium.terminal.ktui.pages.settings.modules import PLUGIN, TOOLS, Modules
from kohakuterrarium.terminal.ktui.pages.settings.rows import (
    Choice,
    Row,
    option_name,
)
from kohakuterrarium.terminal.ktui.pages.settings.servers import ADD_SERVER, SERVER
from kohakuterrarium.terminal.ktui.pages.settings.times import trigger_rows
from kohakuterrarium.terminal.ktui.remote.absence import MARK, absence_of
from kohakuterrarium.terminal.ktui.settings.edit import ADD_PROVIDER
from kohakuterrarium.terminal.ktui.settings.kept import (
    ASKING,
    DOWNLOADS,
    LOGS,
    PICTURES,
    PROCESS,
    SPAWNING,
    SUMMARIES,
)
from kohakuterrarium.terminal.ktui.settings.settings import SESSION_MODEL
from kohakuterrarium.terminal.ktui.shell.attach import shown_folder
from kohakuterrarium.terminal.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import Entry, KtuiShell

THIS_SESSION = "This session"
YOUR_KT = "Your KT"
READ_ONLY = "Read only"
GROUPS = (THIS_SESSION, YOUR_KT, READ_ONLY)

MODEL = "model"
BEFORE = "before"
PLUGINS = "plugins"
LOOK = "look"
PROVIDERS = "providers"
MODELS = "models"
BEHAVIOUR = "behaviour"
KT_ITSELF = "KT itself"
PACKAGES = "packages"
LAYOUT = "renderer"
READING = "…"
NONE = "none"
# the action of the row that stands for the folded models of a provider
MORE = "more"

# what enter does with a row of the kinds ``/config`` lists too
ENTER = {
    "cfg": "actions",
    "model": "choose",
    "setup": "open",
    "lesson": "open",
    "page": "open",
    "around": "open",
}
ADDS = {ADD_PROVIDER, "cfg:model:", "cfg:mcp:"}


@dataclass(frozen=True)
class Reading:
    """What a section says now: its value beside its name, and its rows. ``folded`` are
    those that are only counted until their group is opened."""

    value: str = ""
    rows: list[Row] = field(default_factory=list)
    folded: dict[str, list[Row]] = field(default_factory=dict)


class Source:
    """What sections are read from. What takes a while to read is kept until
    :meth:`forget`."""

    def __init__(self, shell: "KtuiShell", modules: Modules):
        self.shell = shell
        self.modules = modules
        # the creatures and terrariums there are; None until they are read
        self.packages: list[Any] | None = None
        self.installed: list[Row] = []
        # the providers of which every model is shown
        self.unfolded: set[str] = set()

    def forget(self) -> None:
        self.shell.models.forget()
        self.shell.draws.forget()


Read = Callable[[Source, "Entry"], Reading]


@dataclass(frozen=True)
class Section:
    """``listed`` is its group in the ``/config`` list (inline), empty when it has none there.
    ``words`` find it too. ``here``: it is about this computer also when the session runs in
    the KT of another.
    ``alone``: what it is called where its group does not stand above it, when ``title`` says too little there.
    ``whose``: it belongs to one creature. ``seen`` returns what tells that it has to be read
    again though nothing on the page changed it."""

    id: str
    title: str
    about: str
    group: str
    read: Read
    listed: str = ""
    whose: bool = False
    here: bool = False
    words: str = ""
    alone: str = ""
    seen: Callable[[Source, "Entry"], Any] = lambda source, entry: None


def short(model: str) -> str:
    """A model's own name, without its provider and variations."""
    return model.split("@", 1)[0].rpartition("/")[2]


# -- models -------------------------------------------------------------


def _model_reading(source: Source, value: str, listed: Listed, current: str) -> Reading:
    """The variations of the model in use, the models there is a key for, then what each
    provider itself lists."""
    items = model_items(listed.presets, current)
    used = next((i for i in items if i["current"]), None)
    rows: list[Row] = []
    folded: dict[str, list[Row]] = {}

    def end_group(name: str | None) -> None:
        if rest := folded.get(name or ""):
            label = say("{n} more", n=len(rest))
            action = f"{MORE}:{name or ''}"
            rows.append(Row(label, action=action, enter=say("open"), faint=True))

    if used is not None:
        rows += [
            Row(group, choice=Choice(group, tuple(options), used["chosen"][group]))
            for group, options in used["choices"]
        ]
    group = None
    for item in items:
        if not (item["available"] or item["current"]):
            continue
        if item["group"] != group:
            end_group(group)
            group = item["group"]
            rows.append(Row(str(group or say("models")), head=True))
        row = Row(
            item["label"],
            item["detail"] or "",
            action=f"use:{item['value']}",
            enter=say("use it"),
            current=item["current"],
        )
        if item["front"] or (group or "") in source.unfolded:
            rows.append(row)
        else:
            folded.setdefault(group or "", []).append(row)
    end_group(group)
    if listed.why:
        rows.append(Row(say("not read: {why}", why=listed.why), faint=True))
    gone = [i["value"] for i in items if i["provider_missing"]]
    if gone:
        rows.append(Row(say("their provider is gone"), head=True))
        rows += [Row(value, faint=True) for value in gone]
    locked = sum(not i["available"] for i in items) - len(gone)
    if locked:
        more = Row(
            say("{locked} more need a key", locked=locked),
            action=f"section:{PROVIDERS}",
            enter=say("Providers"),
            faint=True,
        )
        rows += [Row(say("without a key"), head=True), more]
    if listed.no_names:
        rows.append(
            Row(
                say("providers not read: {no_names}", no_names=listed.no_names),
                faint=True,
            )
        )
    for got in listed.lists.values():
        rows += _listed_rows(got, current)
    return Reading(value, rows, folded)


def _listed_rows(got: ProviderList, current: str) -> list[Row]:
    again = f"{AGAIN}{got.name}"
    head = Row(group_of(got.name), head=True)
    if got.rows is None:
        return [head, Row(say("reading its list…"), action=again, faint=True)]
    if got.why:
        why = got.why.replace("\n", " ")
        told = Row(say("no list"), why, again, say("read again"), faint=True)
        return [head, told]
    rows = []
    for item in offer_items(got.name, got.rows, current):
        # only a model saved more than once has choices of its name
        names = dict(item["choices"]).get(SAVED_AS)
        detail = (
            say("saved as {names}", names=", ".join(names)) if names else item["detail"]
        )
        rows.append(
            Row(
                item["label"],
                detail or "",
                action=item["value"],
                enter=say("use it"),
                current=item["current"],
            )
        )
    return [
        head,
        *rows,
        Row(say(READ_AGAIN), action=again, enter=say("read again"), faint=True),
    ]


def with_variation(listed: Listed, current: str, group: str, option: str) -> str:
    """The id of the model ``current`` names, with one of its variations changed."""
    items = model_items(listed.presets, current)
    used = next(i for i in items if i["current"])
    chosen = {**used["chosen"], group: option}
    return selector_of({"value": used["value"], "choices": chosen})


def _model(source: Source, entry: "Entry") -> Reading:
    current = model_id(entry.agent)
    value = short(current or entry.view.usage.model) or say("no model")
    listed = source.shell.models.listed(entry)
    reading = _model_reading(source, value, listed, current)
    reading.rows[:0] = _drawing(source, entry)
    return reading


def _drawing(source: Source, entry: "Entry") -> list[Row]:
    """The model that draws, for a creature with the tool for it."""
    draws = source.shell.draws
    if absence_of(entry.creature) is not None:
        return []
    draws.look(entry)
    said = draws.words(entry)
    label = say("Model for pictures")
    return [Row(label, said, action="draws", enter="choose")] if said else []


# -- this session -------------------------------------------------------


def _unread(source: Source, entry: "Entry") -> str:
    """The value of modules that are not known: they are read now, or cannot be."""
    away = absence_of(entry.creature) is not None
    return MARK if away or source.modules.failure(entry) else READING


def _plugins(source: Source, entry: "Entry") -> Reading:
    rows = source.modules.rows(entry, (PLUGIN,))
    if not source.modules.known(entry):
        return Reading(_unread(source, entry), rows)
    switches = [row.on for row in rows if row.on is not None]
    said = say("{on} of {all} on", on=sum(switches), all=len(switches))
    return Reading(said if switches else say(NONE), rows)


def _tools(source: Source, entry: "Entry") -> Reading:
    rows = source.modules.rows(entry, TOOLS)
    if not source.modules.known(entry):
        return Reading(_unread(source, entry), rows)
    off = sum(r.on is False for r in rows)
    return Reading(
        say("{n}, {off} off", n=len(rows), off=off) if off else str(len(rows)), rows
    )


def _servers(source: Source, entry: "Entry") -> Reading:
    """The MCP servers of this creature, and the row that adds one."""
    rows = source.modules.rows(entry, (SERVER,))
    if not source.modules.known(entry):
        return Reading(_unread(source, entry), rows)
    said = say("{on} of {all} on", on=sum(bool(r.on) for r in rows), all=len(rows))
    add = Row(say("+ add an MCP server"), action=ADD_SERVER, enter="add one")
    return Reading(said if rows else say(NONE), [*rows, add])


def _folder(source: Source, entry: "Entry") -> Reading:
    path = shown_folder(entry.agent)
    if not path.name and not path.anchor:
        return Reading(MARK, [Row(say("Folder"), MARK, faint=True)])
    row = Row(say("Folder"), str(path), action="folder", enter=say("change it"))
    return Reading(path.name or str(path), [row])


def _before(source: Source, entry: "Entry") -> Reading:
    """Whether it asks before it changes something."""
    asks = source.shell.asks
    if (away := absence_of(entry.creature)) is not None:
        return Reading("", [Row(away.why, faint=True)])
    if asks.now(entry) is None:
        asks.look(entry)
        return Reading(READING, [Row(say("loading…"), faint=True)])
    rows = [
        Row(
            one["label"],
            one["detail"],
            action=f"asks:{one['value']}",
            enter="choose",
            current=one["current"],
        )
        for one in asks.choices(entry)
    ]
    if rows:
        rows.append(Row(asks.words(entry), faint=True))
    return Reading(asks.short(entry), rows)


def _triggers(source: Source, entry: "Entry") -> Reading:
    rows = trigger_rows(entry)
    count = sum(not row.action.endswith(":") for row in rows)
    return Reading(str(count) if count else say(NONE), rows)


# -- your KT ------------------------------------------------------------


def _listed(items: list[dict]) -> list[Row]:
    """Rows of the entries ``/config`` lists."""
    rows = []
    for item in items:
        action, switch = item["value"], item.get("on")
        word = ENTER.get(action.partition(":")[0], "change")
        if action in ADDS:
            word = "add one"
        elif action == "cfg:catalog:":
            word = "browse"
        rows.append(
            Row(
                item["label"],
                item.get("detail") or "",
                action=action,
                enter="" if switch is not None else word,
                on=switch,
                current=bool(item.get("known")),
            )
        )
    return rows


def _models(source: Source, entry: "Entry") -> Reading:
    settings = source.shell.settings
    used = [i for i in settings.items_of(MODELS) if i["value"] != SESSION_MODEL]
    rows = [
        *_listed(used),
        Row(say("Your models"), head=True),
        *_listed(settings.items_of("your models")),
    ]
    return Reading(short(get_default_model()) or say("no model"), rows)


def _behaviour(source: Source, entry: "Entry") -> Reading:
    rows = _listed(source.shell.settings.items_of(BEHAVIOUR))
    asking = source.shell.kept.now(ASKING)
    said = say("ask first") if asking.get("ask") else say("never ask")
    return Reading(said if asking else "", rows)


def _kt_itself(source: Source, entry: "Entry") -> Reading:
    return Reading("", _listed(source.shell.settings.items_of(KT_ITSELF)))


def _kept(*names: str) -> Callable[[Source, "Entry"], Any]:
    return lambda source, entry: [source.shell.kept.now(name) for name in names]


def _providers(source: Source, entry: "Entry") -> Reading:
    """Those that can be used, then the others."""
    rows = _listed(source.shell.settings.items_of(PROVIDERS))
    [*all_of_them, add] = rows
    known = [row for row in all_of_them if row.current]
    others = [row for row in all_of_them if not row.current]
    if others:
        others = [Row(say("not set up"), head=True), *others]
    said = say("{done} of {all}", done=len(known), all=len(all_of_them))
    return Reading(said, [*known, add, *others])


def _mcp(source: Source, entry: "Entry") -> Reading:
    rows = _listed(source.shell.settings.items_of("mcp"))
    own = sum(row.action not in ADDS for row in rows)
    return Reading(str(own) if own else say(NONE), rows)


def look_key(name: str) -> str:
    """The key of the row of a display setting. The layout is not stepped through: another
    one may have no Settings page."""
    return f"pick:{name}" if name == LAYOUT else name


def _look(source: Source, entry: "Entry") -> Reading:
    rows = []
    for item in source.shell.settings.items_of("display"):
        [[name, options]] = item["choices"]
        now, about = item["chosen"][name], item.get("detail") or ""
        if name == LAYOUT:
            shown = option_name(name, now)
            row = Row(item["label"], shown, action=look_key(name), enter="choose")
        else:
            choice = Choice(name, tuple(options), now, option_name(name, now))
            row = Row(item["label"], about, choice=choice)
        rows.append(row)
    return Reading(option_name("theme", source.shell.config.theme), rows)


# -- read only ----------------------------------------------------------


def _environment(source: Source, entry: "Entry") -> Reading:
    rows = env_rows(entry.agent)
    return Reading(str(len(rows)), rows)


def _cost(source: Source, entry: "Entry") -> Reading:
    return Reading(*cost_rows(source.shell))


def _packages(source: Source, entry: "Entry") -> Reading:
    if source.packages is None:
        return Reading(READING, [Row("loading…", faint=True)])
    rows = [*source.installed, *package_rows(source.packages)]
    return Reading(str(len(source.installed) or say(NONE)), rows)


SECTIONS = (
    Section(
        MODEL,
        "Model",
        "Changes apply from the next request on.",
        THIS_SESSION,
        _model,
        listed="models",
        whose=True,
        seen=lambda source, entry: (
            model_id(entry.agent),
            source.shell.draws.now(entry),
        ),
    ),
    Section(
        BEFORE,
        "Before changes",
        "Whether it asks you before it runs a command or changes something.",
        THIS_SESSION,
        _before,
        whose=True,
        words="ask approve allow permission",
        seen=lambda source, entry: source.shell.asks.now(entry),
    ),
    Section(
        PLUGINS,
        "Plugins",
        "Extra abilities and limits. Changes apply at once.",
        THIS_SESSION,
        _plugins,
        whose=True,
        seen=lambda source, entry: absence_of(entry.creature),
    ),
    Section(
        "tools",
        "Tools",
        "What the creature can call. Changes apply at once.",
        THIS_SESSION,
        _tools,
        whose=True,
        seen=lambda source, entry: absence_of(entry.creature),
    ),
    Section(
        "servers",
        "Its MCP servers",
        "Servers with tools for this creature. A switch here is for it alone.",
        THIS_SESSION,
        _servers,
        whose=True,
        words="mcp server tools connect",
        seen=lambda source, entry: absence_of(entry.creature),
    ),
    Section(
        "folder",
        "Folder",
        "Where its commands run and files are read.",
        THIS_SESSION,
        _folder,
        whose=True,
        seen=lambda source, entry: shown_folder(entry.agent),
    ),
    Section(
        "triggers",
        "Triggers",
        "What wakes the creature by itself: the times you or it set, and what it listens to.",
        THIS_SESSION,
        _triggers,
        whose=True,
        words="timer schedule check every daily",
        seen=lambda source, entry: trigger_rows(entry),
    ),
    Section(
        MODELS,
        "Models",
        "What new creatures start with, and models you added to the built-in ones.",
        YOUR_KT,
        _models,
        listed="models",
        here=True,
        alone="Default and added models",
    ),
    Section(
        PROVIDERS,
        "Providers",
        "Where models come from: keys, sign-ins and servers of your own.",
        YOUR_KT,
        _providers,
        listed="providers",
        here=True,
        words="API keys",
    ),
    Section(
        "mcp",
        "MCP servers",
        "Servers with tools for every creature.",
        YOUR_KT,
        _mcp,
        listed="mcp",
        here=True,
    ),
    Section(
        BEHAVIOUR,
        "Behaviour",
        "Applies to every creature of this KT.",
        YOUR_KT,
        _behaviour,
        listed=BEHAVIOUR,
        seen=_kept(ASKING, SPAWNING, SUMMARIES, PICTURES),
    ),
    Section(
        LOOK,
        "Appearance",
        "Layout, colours and notices of this terminal.",
        YOUR_KT,
        _look,
        listed="display",
    ),
    Section(
        KT_ITSELF,
        "KT itself",
        "Setup, its process and files, and what only the page can set.",
        YOUR_KT,
        _kt_itself,
        listed=KT_ITSELF,
        seen=_kept(PROCESS, LOGS, DOWNLOADS),
    ),
    Section(
        "environment",
        "Environment",
        "Variables the creature's commands see. Names that look secret are left out.",
        READ_ONLY,
        _environment,
        whose=True,
    ),
    Section(
        "cost",
        "Cost",
        "This session, by the price lists of the models' makers.",
        READ_ONLY,
        _cost,
        seen=lambda source, entry: cost_rows(source.shell),
    ),
    Section(
        PACKAGES,
        "Packages",
        "Installed with `kt install`.",
        READ_ONLY,
        _packages,
    ),
)
BY_ID = {section.id: section for section in SECTIONS}
