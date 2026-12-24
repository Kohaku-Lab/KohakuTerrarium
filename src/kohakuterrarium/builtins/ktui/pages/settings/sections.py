"""The sections of the Settings page: their order, what each is about, and how its value and
rows are read.
"""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any

from kohakuterrarium.builtins.command_words.trigger import trigger_kind, trigger_name
from kohakuterrarium.builtins.ktui.attach import working_dir
from kohakuterrarium.builtins.ktui.models.book import Listed
from kohakuterrarium.builtins.ktui.models.items import (
    model_id,
    model_items,
    selector_of,
)
from kohakuterrarium.builtins.ktui.models.lists import ProviderList
from kohakuterrarium.builtins.ktui.models.offers import (
    AGAIN,
    READ_AGAIN,
    SAVED_AS,
    group_of,
    offer_items,
)
from kohakuterrarium.builtins.ktui.pages.settings.facts import (
    cost_rows,
    env_rows,
    package_rows,
)
from kohakuterrarium.builtins.ktui.pages.settings.modules import (
    PLUGIN,
    TOOLS,
    Modules,
)
from kohakuterrarium.builtins.ktui.pages.settings.rows import (
    Choice,
    Row,
    option_name,
)
from kohakuterrarium.builtins.ktui.words import many, say
from kohakuterrarium.llm.profiles.compact_model import get_compact_model
from kohakuterrarium.llm.profiles.resolve import get_default_model
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.terrarium.spawn.settings import load_settings
from kohakuterrarium.utils import log_files

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import Entry, KtuiShell

THIS_SESSION = "This session"
YOUR_KT = "Your KT"
READ_ONLY = "Read only"
GROUPS = (THIS_SESSION, YOUR_KT, READ_ONLY)

MODEL = "model"
PLUGINS = "plugins"
LOOK = "look"
KEYS = "keys"
APPROVALS = "approvals"
SPAWNING = "spawning"
LOGS = "logs"
DEFAULT_MODEL = "default"
COMPACT_MODEL = "compaction"
PACKAGES = "packages"
LAYOUT = "renderer"
READING = "…"
NONE = "none"
# the action of the row that stands for the folded models of a provider
MORE = "more"

# what enter does with a row of the kinds ``/config`` lists too
ENTER = {"key": "set the key", "login": "sign in", "cfg": "actions"}
ADDS = {"cfg:provider:", "cfg:model:", "cfg:mcp:"}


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
        # installed packages; None until they are read
        self.packages: list[Any] | None = None
        # the providers of which every model is shown
        self.unfolded: set[str] = set()

    def forget(self) -> None:
        self.shell.models.forget()


Read = Callable[[Source, "Entry"], Reading]


@dataclass(frozen=True)
class Section:
    """``listed`` is its group in the ``/config`` list (inline), empty when it has none there.
    ``whose``: it belongs to one creature. ``seen`` returns what tells that it has to be read
    again though nothing on the page changed it."""

    id: str
    title: str
    about: str
    group: str
    read: Read
    listed: str = ""
    whose: bool = False
    seen: Callable[[Source, "Entry"], Any] = lambda source, entry: None


# the row that chooses no model for compaction
OWN_MODEL = "The creature's own model"


def short(model: str) -> str:
    """A model's own name, without its provider and variations."""
    return model.split("@", 1)[0].rpartition("/")[2]


# -- models -------------------------------------------------------------


def _models(source: Source, value: str, listed: Listed, current: str) -> Reading:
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
            action=f"section:{KEYS}",
            enter=say("API keys"),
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
        return [head, Row(got.why, action=again, enter=say("read again"), faint=True)]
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
    value = short(current or entry.view.usage.model) or say(NONE)
    return _models(source, value, source.shell.models.listed(entry), current)


def _default_model(source: Source, entry: "Entry") -> Reading:
    current = get_default_model()
    value = short(current) or say(NONE)
    return _models(source, value, source.shell.models.listed(None), current)


def _compact_model(source: Source, entry: "Entry") -> Reading:
    current = get_compact_model()
    own = Row(
        say(OWN_MODEL),
        say("no other model is asked"),
        action="use:",
        enter=say("use it"),
        current=not current,
    )
    value = short(current) or say("its own")
    found = _models(source, value, source.shell.models.listed(None), current)
    return replace(found, rows=[own, *found.rows])


# -- this session -------------------------------------------------------


def _plugins(source: Source, entry: "Entry") -> Reading:
    rows = source.modules.rows(entry, (PLUGIN,))
    if not source.modules.known(entry):
        return Reading(READING, rows)
    on = sum(bool(r.on) for r in rows)
    return Reading(
        say("{on} of {all} on", on=on, all=len(rows)) if rows else say(NONE), rows
    )


def _tools(source: Source, entry: "Entry") -> Reading:
    rows = source.modules.rows(entry, TOOLS)
    if not source.modules.known(entry):
        return Reading(READING, rows)
    off = sum(r.on is False for r in rows)
    return Reading(
        say("{n}, {off} off", n=len(rows), off=off) if off else str(len(rows)), rows
    )


def _folder(source: Source, entry: "Entry") -> Reading:
    path = working_dir(entry.agent)
    row = Row(say("Folder"), str(path), action="folder", enter=say("change it"))
    return Reading(path.name or str(path), [row])


def _trigger_rows(source: Source, entry: "Entry") -> list[Row]:
    manager = getattr(entry.agent, "trigger_manager", None)
    infos = manager.list() if manager is not None else []
    rows = []
    for i in infos:
        name = trigger_name(i.trigger_id, i.trigger_type)
        kind = trigger_kind(i.trigger_type)
        told = [
            say("waits" if i.running else "stopped"),
            *([] if name.startswith(kind) else [kind]),
            say("since {when}", when=f"{i.created_at:%m-%d %H:%M}"),
        ]
        rows.append(Row(name, " · ".join(told)))
    return rows


def _triggers(source: Source, entry: "Entry") -> Reading:
    rows = _trigger_rows(source, entry)
    return Reading(str(len(rows)) if rows else say(NONE), rows)


# -- your KT ------------------------------------------------------------


def _listed(items: list[dict]) -> list[Row]:
    """Rows of the entries ``/config`` lists."""
    rows = []
    for item in items:
        action = item["value"]
        word = ENTER.get(action.partition(":")[0], "")
        if action in ADDS:
            word = say("add one")
        elif action == "cfg:catalog:":
            word = "browse"
        rows.append(
            Row(item["label"], item.get("detail") or "", action=action, enter=word)
        )
    return rows


def _approvals(source: Source, entry: "Entry") -> Reading:
    [item] = source.shell.settings.items_of(APPROVALS)
    row = Row(item["label"], item["detail"], action=item["value"], enter="choose")
    return Reading(say("on" if approvals.asks() else "off"), [row])


def _spawning(source: Source, entry: "Entry") -> Reading:
    [item] = source.shell.settings.items_of(SPAWNING)
    row = Row(item["label"], item["detail"], action=item["value"], enter="change")
    return Reading(str(load_settings().first), [row])


def _logs(source: Source, entry: "Entry") -> Reading:
    [item] = source.shell.settings.items_of(LOGS)
    row = Row(item["label"], item["detail"], action=item["value"], enter="change")
    days = log_files.load_settings().keep_days
    kept = many(days, "{n} day", "{n} days")
    return Reading(say("all kept") if days == log_files.KEEP_ALL else kept, [row])


def _keys(source: Source, entry: "Entry") -> Reading:
    items = source.shell.settings.items_of(KEYS)
    known = [bool(item.get("known")) for item in items]
    rows = [replace(r, current=k) for r, k in zip(_listed(items), known)]
    return Reading(say("{done} of {all}", done=sum(known), all=len(items)), rows)


def _list_of(group: str) -> Read:
    def read(source: Source, entry: "Entry") -> Reading:
        items = source.shell.settings.items_of(group)
        own = sum(
            item["value"] not in ADDS and item["value"] != "cfg:catalog:"
            for item in items
        )
        return Reading(str(own) if own else say(NONE), _listed(items))

    return read


def _look(source: Source, entry: "Entry") -> Reading:
    rows = []
    for item in source.shell.settings.items_of("display"):
        [[name, options]] = item["choices"]
        now, about = item["chosen"][name], item.get("detail") or ""
        if name == LAYOUT:
            # not stepped through: another layout may have no Settings page
            shown = option_name(name, now)
            row = Row(item["label"], shown, action=f"pick:{name}", enter="choose")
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
    rows = package_rows(source.packages)
    return Reading(str(len(source.packages) or say(NONE)), rows)


SECTIONS = (
    Section(
        MODEL,
        "Model",
        "Changes apply from the next request on.",
        THIS_SESSION,
        _model,
        listed="models",
        whose=True,
        seen=lambda source, entry: model_id(entry.agent),
    ),
    Section(
        PLUGINS,
        "Plugins",
        "Extra abilities and limits. Changes apply at once.",
        THIS_SESSION,
        _plugins,
        whose=True,
    ),
    Section(
        "tools",
        "Tools",
        "What the creature can call. Changes apply at once.",
        THIS_SESSION,
        _tools,
        whose=True,
    ),
    Section(
        "folder",
        "Folder",
        "Where its commands run and files are read.",
        THIS_SESSION,
        _folder,
        whose=True,
        seen=lambda source, entry: working_dir(entry.agent),
    ),
    Section(
        "triggers",
        "Triggers",
        "What wakes the creature by itself. The creature sets them.",
        THIS_SESSION,
        _triggers,
        whose=True,
        seen=_trigger_rows,
    ),
    Section(
        DEFAULT_MODEL,
        "Default model",
        "For new creatures that name none.",
        YOUR_KT,
        _default_model,
        listed="models",
    ),
    Section(
        COMPACT_MODEL,
        "Model for compaction",
        "Summarizes older messages when a conversation gets long. A creature may name another.",
        YOUR_KT,
        _compact_model,
        listed="models",
    ),
    Section(
        APPROVALS,
        "Ask before changes",
        "Whether creatures ask before they run a command or change something.",
        YOUR_KT,
        _approvals,
        listed="approvals",
        seen=lambda source, entry: approvals.asks(),
    ),
    Section(
        SPAWNING,
        "Spawned creatures",
        "How many may live below one that a creature made. Privileged ones have no limit.",
        YOUR_KT,
        _spawning,
        listed="spawning",
        seen=lambda source, entry: load_settings(),
    ),
    Section(
        KEYS,
        "API keys",
        "Keys and sign-ins, one per provider. Kept on this computer.",
        YOUR_KT,
        _keys,
        listed="keys",
    ),
    Section(
        "providers",
        "Providers",
        "Where models are served from.",
        YOUR_KT,
        _list_of("providers"),
        listed="providers",
    ),
    Section(
        "models",
        "Your models",
        "Models you added to the built-in ones.",
        YOUR_KT,
        _list_of("your models"),
        listed="your models",
    ),
    Section(
        "mcp",
        "MCP servers",
        "Tool servers new sessions can use.",
        YOUR_KT,
        _list_of("mcp"),
        listed="mcp",
    ),
    Section(
        LOOK,
        "Look",
        "Layout, colours and notices of this terminal.",
        YOUR_KT,
        _look,
        listed="display",
    ),
    Section(
        LOGS,
        "Log files",
        "KT deletes its own old log files; sessions are not touched.",
        YOUR_KT,
        _logs,
        listed="logs",
        seen=lambda source, entry: log_files.load_settings(),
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
