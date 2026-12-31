"""The parts that the config of a creature names and nobody has any more."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

from kohakuterrarium.bootstrap.subagents import unavailable_builtin
from kohakuterrarium.bootstrap.unknown import (
    no_package_subagent,
    no_package_tool,
    no_plugin,
)
from kohakuterrarium.builtins.plugin_catalog import lookup_plugin
from kohakuterrarium.builtins.tool_catalog import is_builtin_tool
from kohakuterrarium.core.config.origin import base_with_entry
from kohakuterrarium.packages.gone import gone_plugin
from kohakuterrarium.packages.resolve import (
    declared_by,
    package_ref,
    resolve_package_subagent,
    resolve_package_tool,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.tool_names import current_tool_name

in_all_languages = deferred("kohakuterrarium.core.config.words:in_all_languages")


def gone_rows(cfg: Any, folder: Path | None = None) -> Iterator[dict[str, Any]]:
    """``{kind, index, name, message}`` of each such entry of ``cfg``.

    ``folder`` is that of the creature; without it the files of its own code are not
    looked for.
    """
    looks = (("tools", _tool), ("subagents", _subagent), ("plugins", _plugin))
    for kind, look in looks:
        for index, entry in enumerate(getattr(cfg, kind)):
            name, message = look(entry)
            if name and not message and folder is not None:
                message = _no_file(entry, folder)
            if name and message:
                yield {"kind": kind, "index": index, "name": name, "message": message}


def gone_parts(cfg: Any, folder: Path) -> dict[str, dict[str, dict[str, Any]]]:
    """By kind and name, what is said of each part of a creature that is gone.

    ``base`` is where the creature is kept that it is inherited from, ``""`` for a part
    of its own.
    """
    found: dict[str, dict[str, dict[str, Any]]] = {}
    for row in gone_rows(cfg, folder):
        base = base_with_entry(folder, row["kind"], row["name"])
        said = {
            "message": row["message"],
            "said": in_all_languages(row["message"]),
            "base": (package_ref(base) or str(base)) if base else "",
        }
        found.setdefault(row["kind"], {})[row["name"]] = said
    return found


def _tool(entry: Any) -> tuple[str, str]:
    name = entry.name
    if entry.type == "builtin" and not is_builtin_tool(current_tool_name(name)):
        return name, f"no builtin tool named {name!r}"
    if entry.type == "package" and not entry.module:
        return name, "" if resolve_package_tool(name) else no_package_tool(name)
    return name, ""


def _subagent(entry: Any) -> tuple[str, str]:
    name = entry.name
    if unavailable_builtin(entry):
        return name, f"no builtin sub-agent named {name!r}"
    if entry.type == "package" and not entry.module:
        return name, "" if resolve_package_subagent(name) else no_package_subagent(name)
    return name, ""


def _plugin(entry: Any) -> tuple[str, str]:
    entry = {"name": entry} if isinstance(entry, str) else entry
    name, module = str(entry.get("name") or ""), str(entry.get("module") or "")
    if not name or lookup_plugin(name) is not None:
        return name, ""
    if gone := gone_plugin(name, module):
        return name, gone
    known = module or declared_by("plugins", name) is not None
    return name, "" if known else no_plugin(name)


def _no_file(entry: Any, folder: Path) -> str:
    """What to say of an entry whose own code is not in its file any more."""
    of = entry.get if isinstance(entry, dict) else lambda key: getattr(entry, key, None)
    module = str(of("module") or "")
    if of("type") != "custom" or not module.endswith(".py") or module.startswith("@"):
        return ""
    file = folder / module
    return "" if file.is_file() else f"Module file not found: {file}"


__all__ = ["gone_parts", "gone_rows"]
