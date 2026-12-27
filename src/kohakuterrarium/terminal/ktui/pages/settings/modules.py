"""A creature's modules (plugins, tools, sub-agents, MCP servers) for the Settings page: their
inventory, switching one on or off, and its options in a form. Works on a local engine and on a session
in a server alike.
"""

import re
import time
from collections.abc import Awaitable
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Picker

from kohakuterrarium.builtins.command_words.origins import said_origin
from kohakuterrarium.builtins.module_words import (
    ModuleWords,
    holder_of,
    together,
    why_held,
)
from kohakuterrarium.terminal.ktui.format import one_line
from kohakuterrarium.terminal.ktui.pages.settings.options import (
    NO_VALUE,
    field,
    parse,
    plain,
)
from kohakuterrarium.terminal.ktui.pages.settings.rows import Row
from kohakuterrarium.terminal.ktui.remote.absence import absence_of
from kohakuterrarium.studio.sessions.creature.servers import add_servers, remove_server
from kohakuterrarium.terminal.ktui.words import many, reason_of, said_by_server, say
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.wording.language import system_language

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import Entry, KtuiShell

logger = get_logger(__name__)

PLUGIN = "plugin"
TOOLS = ("native_tool", "tool", "subagent")
SERVER = "mcp"
# the row that gives this creature a server of its own
ADD_SERVER = "server:"
_WHOSE = {
    "everyone": "for every creature",
    "config": "from its config",
    "session": "only this one",
}
# What a kind is called where its rows stand among others.
_KINDS = {"native_tool": "native tool", "subagent": "sub-agent"}
# the one field of a module that keeps values it has no schema for
ALL_OPTIONS = "options"
# a list that could not be read is asked for again when it is looked at after this time
AGAIN_SECONDS = 5.0


def module_service(shell: "KtuiShell") -> Any:
    """The four module calls (list, options, set options, toggle) for the shell's engine."""
    remote = getattr(shell.engine, "remote_service", None)
    return remote if remote is not None else LocalTerrariumService(shell.engine)


# The section in ``section/card``; that of a package has a slash of its own.
_SECTION = re.compile(r"ext:[^/]+/[^/]+|[^/]+")


def _about(module: dict) -> str:
    """What it is, where it comes from, and what it does."""
    kind = say("sub-agent") if module.get("type") == "subagent" else ""
    label = said_origin(module, say)
    description = plain(ModuleWords(module, system_language()).about, 300)
    return " · ".join(part for part in (kind, label, description) if part)


def _server(module: dict) -> Row:
    """An MCP server: whence it is, and how it stands."""
    said = [say(_WHOSE.get(module["source"], module["source"]))]
    match module["status"]:
        case "connected":
            count = len(module["tools"])
            said.append(many(count, "{n} tool", "{n} tools"))
        case "connecting":
            said.append(say("connecting…"))
        case "waiting":
            said.append(say("connects with the next message"))
        case "failed":
            said.append(one_line(said_by_server(module["error"]), 200))
    added = module["source"] == "session"
    return Row(
        label=module["name"],
        detail=" · ".join(said),
        action=f"module:{SERVER}:{module['name']}",
        enter="actions" if added or module["status"] == "failed" else "",
        on=module["enabled"],
    )


def _switch(module: dict) -> Row:
    label, detail = module["name"], _about(module)
    if module.get("held_back_by"):
        label = f"  {label}"
    if module.get("group"):
        words = ModuleWords(module, system_language())
        now = words.standing if module.get("enabled") else ""
        between = "" if not now or now.endswith("。") else " "
        label, detail = f"  {words.part}", f"{now}{between}{detail}"
    return Row(
        label=label,
        detail=detail,
        action=f"module:{module['type']}:{module['name']}",
        enter="options" if module.get("schema") or module.get("options") else "",
        on=module.get("enabled"),
    )


def _held(tool: dict, loaded: list[dict]) -> Row:
    """The row above tools that a plugin keeps back now: why, and the way to its page."""
    plugin = holder_of(tool, loaded) or {}
    words = ModuleWords(plugin, system_language())
    to_turn_on = plugin.get("standing") in ("closed", "missing")
    page = f"page:{at}" if to_turn_on and (at := page_of([plugin])) else ""
    why = why_held(tool, loaded, system_language())
    return Row(words.part, why, action=page, enter="open" if page else "")


def _entry(modules: list[dict], loaded: list[dict]) -> list[Row]:
    """A module, or what several of them are together: a row that leads to their page
    and a switch for each."""
    if modules[0]["type"] == SERVER:
        return [_server(m) for m in modules]
    rows = [row for m in modules for row in (_switch(m), *_gaps(m))]
    if modules[0].get("held_back_by"):
        return [_held(modules[0], loaded), *rows]
    if not modules[0].get("group"):
        return rows
    words = ModuleWords(modules[0], system_language())
    page = f"page:{at}" if (at := page_of(modules)) else ""
    enter = "open" if page else ""
    return [Row(words.group, words.group_about, action=page, enter=enter), *rows]


def page_of(modules: list[dict]) -> str:
    """The section of the settings page that is about these modules, or nothing."""
    places = (_SECTION.match(str(m.get("settings_at") or "")) for m in modules)
    return next((place[0] for place in places if place), "")


def _gaps(module: dict) -> list[Row]:
    """What a guard that is on cannot hold back, below its switch."""
    if not module.get("enabled"):
        return []
    words = ModuleWords(module, system_language())
    first: list[Row] = []
    more: list[Row] = []
    for gap in module.get("gaps") or ():
        key = f"gap.{gap['what']}"
        if label := words.option(key, "label"):
            about = gap.get("names") or ()
            names = ", ".join(about)
            detail = plain(
                " ".join(filter(None, (words.option(key, "doc"), names))), 400
            )
            rows = first if gap.get("first") else more
            if gap["what"] == "cost_price" and about:
                model = about[0].partition("@")[0]
                rows.append(Row(label, detail, f"cfg:model:{model}", "give its price"))
            else:
                rows.append(Row(label, detail, faint=True))
    head = words.option("gap.more" if first else "gap", "label")
    return [*first, *([Row(head, faint=True)] if more and head else ()), *more]


class Modules:
    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        # what was read, by creature
        self.loaded: dict[str, list[dict]] = {}
        self._loading: set[str] = set()
        # why the last try gave nothing, and when that was
        self._failed: dict[str, tuple[str, float]] = {}

    def failure(self, entry: "Entry") -> str:
        """Why they are not known, just after a try; else empty."""
        why, at = self._failed.get(entry.creature.creature_id, ("", 0.0))
        return why if time.monotonic() - at < AGAIN_SECONDS else ""

    def known(self, entry: "Entry") -> bool:
        return entry.creature.creature_id in self.loaded

    def rows(self, entry: "Entry", kinds: tuple[str, ...]) -> list[Row]:
        """The modules of ``kinds`` (read in the background the first time)."""
        cid = entry.creature.creature_id
        if cid not in self.loaded:
            if (away := absence_of(entry.creature)) is not None:
                return [Row(away.why, faint=True)]
            if why := self.failure(entry):
                return [Row(say("not read: {why}", why=why), faint=True)]
            if cid not in self._loading:
                self._loading.add(cid)
                self.shell.spawn(self.load(cid))
            return [Row(say("loading…"), faint=True)]
        loaded = self.loaded[cid]
        # what an unlisted plugin keeps back is no more to be seen than the plugin
        shown = [
            m for m in loaded if (holder_of(m, loaded) or {}).get("listed") is not False
        ]
        return [
            row
            for kind in kinds
            for modules in together(m for m in shown if m["type"] == kind)
            for row in _entry(modules, loaded)
        ]

    async def load(self, cid: str) -> None:
        try:
            self.loaded[cid] = list(await module_service(self.shell).list_modules(cid))
        except Exception as exc:
            logger.debug("modules not listed", error=str(exc))
            self._failed[cid] = (one_line(reason_of(exc), 120), time.monotonic())
        finally:
            self._loading.discard(cid)
        self.shell.chrome.pages.settings.reload()

    def _find(self, cid: str, what: str) -> dict | None:
        kind, _, name = what.partition(":")
        found = (
            m
            for m in self.loaded.get(cid, [])
            if m["type"] == kind and m["name"] == name
        )
        return next(found, None)

    # -- actions, on ``<type>:<name>`` -----------------------------------

    async def menu(self, entry: "Entry", what: str) -> None:
        """What can be done with a module, in a list (where no page shows its switch)."""
        module = self._find(entry.creature.creature_id, what)
        if module is None:
            return
        actions = []
        if module.get("enabled") is not None:
            verb = say("switch off") if module["enabled"] else say("switch on")
            actions.append({"label": verb, "value": "toggle"})
        if module.get("schema") or module.get("options"):
            actions.append({"label": say("edit options…"), "value": "options"})
        if not actions:
            self.shell.app.notify(
                say("{name} has nothing to set", name=module["name"]), "info"
            )
            return
        title = f"{say(_KINDS.get(module['type'], module['type']))} · {module['name']}"
        match await self.shell.panel(Picker(items=actions, title=title)):
            case "toggle":
                await self.toggle(entry, what)
            case "options":
                await self.options(entry, what)

    async def menu_of_group(self, entry: "Entry", group: str) -> None:
        """The switches of the plugins that are one entry, and the page about them."""
        loaded = self.loaded.get(entry.creature.creature_id, [])
        found = together(m for m in loaded if m.get("group") == group)
        if not found:
            return
        [modules] = found
        actions = []
        for module in modules:
            words = ModuleWords(module, system_language())
            mark = "[✓]" if module["enabled"] else "[ ]"
            what = f"{module['type']}:{module['name']}"
            now = words.standing if module["enabled"] else ""
            actions.append(
                {"label": f"{mark} {words.part}", "detail": now or None, "value": what}
            )
        if page := page_of(modules):
            label = say("Settings on the page")
            actions.append({"label": label, "value": f"page:{page}"})
        title = ModuleWords(modules[0], system_language()).group
        chosen = await self.shell.panel(Picker(items=actions, title=title))
        if chosen and chosen.startswith("page:"):
            await self.shell.settings.act(chosen)
        elif chosen:
            await self.toggle(entry, chosen)

    async def toggle(self, entry: "Entry", what: str) -> None:
        shell, cid = self.shell, entry.creature.creature_id
        kind, _, name = what.partition(":")
        shown = self._find(cid, what)
        wanted = None if shown is None else not shown.get("enabled")
        try:
            service = module_service(shell)
            result = await service.toggle_module(cid, kind, name, wanted) or {}
        except Exception as exc:
            shell.app.notify(f"{name}: {one_line(reason_of(exc), 300)}", "error")
        else:
            state = "on" if result.get("enabled") else "off"
            said = say(
                f"{{name}}: {state} for {{whom}}", name=name, whom=entry.view.name
            )
            shell.app.notify(said, "success")
            if result.get("warning"):
                shell.app.notify(one_line(result["warning"], 120), "warning")
        await self.load(cid)

    async def server(self, entry: "Entry", name: str) -> None:
        """What can be done with an MCP server beside its switch."""
        module = self._find(entry.creature.creature_id, f"{SERVER}:{name}")
        if module is None:
            return
        actions = []
        if module["status"] == "failed":
            actions.append({"label": say("try it again"), "value": "again"})
        if module["source"] == "session":
            actions.append({"label": say("remove"), "value": "remove"})
        title = say("MCP server {name}", name=name)
        match await self.shell.panel(Picker(items=actions, title=title)):
            case "again":
                service, cid = module_service(self.shell), entry.creature.creature_id
                await self._change(
                    entry, service.toggle_module(cid, SERVER, name, True)
                )
            case "remove":
                await self._change(entry, self._remove_server(entry, name))

    async def add_server(self, entry: "Entry") -> None:
        """Give this creature alone the servers of a pasted text."""
        servers = await self.shell.config_edit.pasted_servers()
        if servers and await self._change(entry, self._add_servers(entry, servers)):
            names = ", ".join(one["name"] for one in servers)
            said = say(
                "{names} added for {whom} only", names=names, whom=entry.view.name
            )
            self.shell.app.notify(said, "success")

    async def _add_servers(self, entry: "Entry", servers: list[dict]) -> None:
        engine, cid = self.shell.engine, entry.creature.creature_id
        if (remote := getattr(engine, "remote_service", None)) is not None:
            await remote.add_servers(cid, servers)
        else:
            await add_servers(LocalTerrariumService(engine), cid, servers)

    async def _remove_server(self, entry: "Entry", name: str) -> None:
        engine, cid = self.shell.engine, entry.creature.creature_id
        if (remote := getattr(engine, "remote_service", None)) is not None:
            await remote.remove_server(cid, name)
        else:
            await remove_server(LocalTerrariumService(engine), cid, name)

    async def _change(self, entry: "Entry", change: Awaitable[Any]) -> bool:
        """Do it and read the modules again; False when it was refused, which is told."""
        try:
            await change
        except Exception as exc:
            self.shell.app.notify(one_line(reason_of(exc), 300), "error")
            return False
        await self.load(entry.creature.creature_id)
        return True

    async def options(self, entry: "Entry", what: str) -> None:
        """The module's options as typed fields; a value it does not take stays in the form,
        with the reason beside it."""
        shell, cid = self.shell, entry.creature.creature_id
        kind, _, name = what.partition(":")
        service = module_service(shell)
        current = await service.get_module_options(cid, kind, name)
        values = dict(current.get("options") or {})
        schema = dict(current.get("schema") or {})
        if not schema and values:
            schema, values = {ALL_OPTIONS: {"type": "dict"}}, {ALL_OPTIONS: values}
        if not schema:
            shell.app.notify(say("{name} has no options", name=name), "info")
            return
        words = ModuleWords({"type": kind, "name": name}, system_language())
        fields = [
            field(key, spec, values.get(key), words) for key, spec in schema.items()
        ]

        async def save(answers: dict[str, str]) -> dict[str, str]:
            changed, wrong = _changed(schema, fields, answers)
            if wrong or not changed:
                return wrong
            sent = changed.get(ALL_OPTIONS) if ALL_OPTIONS in schema else None
            try:
                await service.set_module_options(cid, kind, name, sent or changed)
            except Exception as exc:
                return _blame(str(exc), schema)
            shell.app.notify(
                say("{name}: saved for {whom}", name=name, whom=entry.view.name),
                "success",
            )
            return {}

        title = say("{name} · options for {whom}", name=name, whom=entry.view.name)
        if await shell.forms.ask(title, fields, save) is not None:
            await self.load(cid)


def _changed(
    schema: dict, fields: list[dict], answers: dict[str, str]
) -> tuple[dict[str, Any], dict[str, str]]:
    """The answers that differ from what the form opened with, as values; and why some are
    not taken. An untouched option is not sent, so it keeps following its default."""
    changed: dict[str, Any] = {}
    wrong: dict[str, str] = {}
    for f in fields:
        key, answer = f["name"], str(answers.get(f["name"], ""))
        if answer == f["value"]:
            continue
        try:
            value = parse(schema[key], answer)
        except ValueError as exc:
            wrong[key] = str(exc)
            continue
        if value is NO_VALUE:
            wrong[key] = say("needs a value")
        else:
            changed[key] = value
    return changed, wrong


def _blame(error: str, schema: dict) -> dict[str, str]:
    """A refusal of the module, beside the option it names."""
    named = next((key for key in schema if f"'{key}'" in error), "")
    return {named: one_line(error, 160)}
