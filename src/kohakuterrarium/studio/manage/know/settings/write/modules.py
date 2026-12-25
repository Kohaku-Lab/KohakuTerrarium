"""Tools and plugins, and their options, for every new session."""

import re
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.identity.module_defaults import (
    list_defaults,
    patch_defaults,
)
from kohakuterrarium.studio.manage.know.settings.write.kinds import (
    Changed,
    Writer,
    names_secret,
    only,
    said,
    switch,
)
from kohakuterrarium.studio.setup.approvals import default_changed

_BARE_LIST = re.compile(r"\[[\w.@/-]+(,\s*[\w.@/-]+)*\]")
_TAKES = {
    "name": "the tool or plugin; settings/modules/NAME of kt_look has its options",
    "on": "on or off, for a plugin",
    "options": "an object of the options to change; null brings a default back",
    "type": "tool, native_tool or plugin, when two have the same name",
}


def _find(name: str, kind: str = "") -> dict[str, Any]:
    wanted = name.strip().lower()
    found = [
        module
        for module in list_defaults()
        if module["name"].lower() == wanted and kind in ("", module["type"])
    ]
    if not found:
        raise InvalidRequestError(
            f"No tool or plugin {name!r}. settings/modules of kt_look lists them"
        )
    if len(found) > 1:
        types = ", ".join(module["type"] for module in found)
        raise InvalidRequestError(f"{name!r} is there as {types}: say which as 'type'")
    return found[0]


def _shown(option: str, value: Any) -> str:
    """The value of an option; of one that holds a secret only whether it is set."""
    if names_secret(option):
        return "set" if value else "not set"
    return said(value)


def options_of(here: Any, name: str) -> list[str]:
    """What one tool or plugin is for, and each option with its value; blocks."""
    module = _find(name)
    about = " ".join(str(module.get("description") or "").split())
    lines = [f"{module['type']} {module['name']}: {about}"]
    if module["type"] == "plugin":
        lines.append(f"Now: {said(bool(module['enabled']))}")
    for option, spec in module["schema"].items():
        choices = spec.get("values")
        kind = f"one of {', '.join(map(str, choices))}" if choices else spec.get("type")
        doc = " ".join(str(spec.get("doc") or "").split())
        value = _shown(option, module["options"].get(option))
        lines.append(f"- {option} ({kind}): {doc} Now: {value}")
    return lines


def _write(here: Any, given: dict[str, Any]) -> list[Changed]:
    only(given, _TAKES)
    if not given.get("name"):
        raise InvalidRequestError("'name' is the tool or plugin to change")
    kind = str(given.get("type") or "")
    before = _find(str(given["name"]), kind)
    name, kind = before["name"], before["type"]
    options = given.get("options") or {}
    if not isinstance(options, dict):
        raise InvalidRequestError("'options' is an object of names and values")
    if secret := [option for option in options if names_secret(option)]:
        raise InvalidRequestError(
            f"{', '.join(secret)} holds a secret; the user fills it in on the page"
        )
    options = {name: _unquoted(value) for name, value in options.items()}
    enabled = switch(given["on"]) if given.get("on") is not None else None
    if enabled is None and not options:
        raise InvalidRequestError("Give 'on' or 'options'")
    patch_defaults(kind, name, options, enabled=enabled)
    default_changed(kind, name, enabled)
    after = _find(name, kind)
    changes = []
    if enabled is not None and bool(before["enabled"]) != enabled:
        was = bool(before["enabled"])
        changes.append(
            Changed(name, said(was), said(enabled), {"name": name, "on": was})
        )
    for option in options:
        was, now = before["options"].get(option), after["options"].get(option)
        if was != now:
            back = {"name": name, "options": {option: was}}
            changes.append(Changed(f"{name} {option}", said(was), said(now), back))
    return changes


def _unquoted(value: Any) -> Any:
    """The list that ``[a, b]`` means, which a shell leaves of ``["a", "b"]``."""
    if isinstance(value, str) and _BARE_LIST.fullmatch(value):
        return [one.strip() for one in value[1:-1].split(",")]
    return value


MODULES = Writer(
    lambda here: _TAKES,
    _write,
    "New sessions start with it. Those that are there keep theirs: kt_change(action='switch') "
    "turns it on or off for one creature, its options the user sets under Tools & "
    "Plugins. Whether creatures ask first is one switch for all sessions: "
    "kt_set(setting='approvals').",
)

__all__ = ["MODULES", "options_of"]
