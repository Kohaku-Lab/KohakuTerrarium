"""What a creature can be given: from KT, the workspace and the installed packages."""

from collections.abc import Callable
from typing import Any

from kohakuterrarium.llm.profiles.resolve import get_default_model, list_all
from kohakuterrarium.llm.presets.usable import with_options
from kohakuterrarium.studio.catalog.builtins import (
    list_builtin_subagent_entries,
    list_builtin_tool_entries,
)
from kohakuterrarium.studio.catalog.catalog_sources import (
    dedupe_preserve_order,
    package_entries,
    workspace_manifest_entries,
)
from kohakuterrarium.studio.editors.workspace.fs import LocalWorkspace

# What wakes a creature by itself, as its config writes it.
_WAKES = (
    ("timer", "every so many seconds; options: interval"),
    (
        "schedule",
        "by the clock; options, one of: daily_at ('09:00'), hourly_at (minute "
        "0 to 59), every_minutes; beside it, for certain days only: days ([mon, thu], "
        "[5, last]: weekdays, days of the month, its last day)",
    ),
    (
        "happening",
        "something happens on a device of the user; options: what (charging, unplugged, "
        "tag, arrived, left), which (the name of the NFC tag or of the place), between "
        "(['18:00', '06:00']), days",
    ),
    ("channel", "a message in a channel of its team; options: channel, filter_sender"),
    ("context", "its context changed; options: debounce_ms"),
    ("custom", "a trigger of its own; module and class, as for a tool"),
)
_BUILTIN: dict[str, Callable[[], list[dict]]] = {
    "tools": list_builtin_tool_entries,
    "subagents": list_builtin_subagent_entries,
    "triggers": lambda: [{"name": f"type: {k}", "description": v} for k, v in _WAKES],
    "plugins": lambda: [],
}
KINDS = (*_BUILTIN, "creatures", "models")


def offers(workspace: str, kind: str, words: str = "") -> str:
    """One line for each thing of ``kind`` that fits every word (requires blocking)."""
    if kind == "models":
        lines = [f"The default is {get_default_model() or 'not chosen yet'}."]
        lines += [
            _line(_model(one), one.get("model", ""))
            for one in list_all()
            if one.get("available", True)
        ]
    else:
        lines = [_entry(one) for one in _entries(workspace, kind)]
    wanted = words.lower().split()
    fits = [one for one in lines if all(word in one.lower() for word in wanted)]
    return "\n".join(fits) or f"KT has no {kind} for {words!r}."


def _model(one: dict[str, Any]) -> str:
    """What a config writes as ``llm``, with the options it may add."""
    selector = f"{one.get('provider', '')}/{one['name']}"
    return with_options(selector, one.get("variation_groups") or {})


def _entries(workspace: str, kind: str) -> list[dict]:
    ws = LocalWorkspace.open(workspace)
    if kind == "creatures":
        return [*ws.list_creatures(), *package_entries(kind)]
    known = [
        *_BUILTIN[kind](),
        *workspace_manifest_entries(ws, kind),
        *package_entries(kind),
    ]
    return dedupe_preserve_order(known)


def _entry(one: dict[str, Any]) -> str:
    """The name and purpose of an entry, and how a config names one that is not built in."""
    how = one.get("ref") or ""
    if one.get("module"):
        target = one.get("class_name") or one.get("config") or ""
        how = f"type: {one.get('type')}, module: {one['module']}, class: {target}"
    return _line(one["name"], str(one.get("description") or ""), how)


def _line(name: str, about: str, how: str = "") -> str:
    said = f"- {name}: {' '.join(about.split())}" if about else f"- {name}"
    return f"{said} ({how})" if how else said


__all__ = ["KINDS", "offers"]
