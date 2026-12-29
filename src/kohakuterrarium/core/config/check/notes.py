"""What a creature config says and KT does not use."""

from collections.abc import Iterable, Iterator
from typing import Any

from kohakuterrarium.core.config.creature_servers import is_switch
from kohakuterrarium.looks import named
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.wording.config_values import is_name
from kohakuterrarium.utils.wording.near_words import close_to

sandbox_profile = deferred_module("kohakuterrarium.modules.sandbox.profile")

# What a creature may write under ``controller:`` as well as beside it.
CONTROLLER_KEYS = frozenset("""
llm llm_profile model provider variation_selections variation auth_mode api_key_env
key_name base_url temperature max_tokens reasoning_effort service_tier extra_body retry_policy
outage tool_doc_mode background_jobs mcp_tool_listing include_tools_in_prompt
include_hints_in_prompt max_messages ephemeral pwd_guard sanitize_orphan_tool_calls
tool_format
""".split())
# Known, and without effect.
_GONE = {
    "sanitize_orphan_tool_calls": "every call in a request has its answer by itself",
}
CREATURE_KEYS = CONTROLLER_KEYS | frozenset("""
name version description controller system_prompt system_prompt_file
prompt_context_files input triggers tools subagents fork_enabled project_subagents output compact
startup_trigger termination max_iterations default_plugins session_key mcp_servers
plugins memory history output_wiring skills disable_provider_tools
skill_index_budget_bytes framework_hint_overrides framework_hints subagent_models
child_models spawn attention base_config no_inherit prompt_mode look works_at
package_tools_here
""".split())
_COMPACT_KEYS = frozenset(
    "max_tokens at_most threshold target keep_recent_turns enabled cooldown_seconds"
    " compact_model when_idle".split()
)
_BLOCK_KEYS = {
    "controller": CONTROLLER_KEYS,
    "input": frozenset({"type", "module", "class", "prompt", "options", "name"}),
    "output": frozenset(
        "type module class controller_direct named_outputs options name".split()
    ),
    "compact": _COMPACT_KEYS,
    "startup_trigger": frozenset({"prompt"}),
    "termination": frozenset(
        "max_turns max_tokens max_duration idle_timeout keywords".split()
    ),
}
_ENTRY_KEYS = frozenset({"name", "type", "module", "class", "options"})
_LIST_KEYS = {
    "tools": _ENTRY_KEYS | {"doc", "doc_mode", "guidance"},
    "plugins": _ENTRY_KEYS | {"class_name", "description"},
    "mcp_servers": frozenset(
        "name transport command args env url headers cwd connect_timeout enabled".split()
    ),
    "output_wiring": frozenset(
        "to with_content prompt prompt_format allow_self_trigger".split()
    ),
}
_TRIGGER_KEYS = {
    "timer": {"interval", "immediate"},
    "schedule": {"daily_at", "hourly_at", "every_minutes", "days"},
    "happening": {"what", "which", "between", "days"},
    "context": {"debounce_ms"},
    "channel": {"channel", "filter_sender"},
}
_NAMES = ("subagents", "plugins", "default_plugins", "skills", "disable_provider_tools")


def slips(place: str, block: Any, known: Iterable[str]) -> Iterator[str]:
    """A sentence for each key of ``block`` that looks like a known one."""
    for key in block if isinstance(block, dict) else ():
        if meant := close_to(key, known):
            where = f"{place}.{key}" if place else key
            yield f"`{where}` is a key KT does not know; did you mean `{meant}`?"


def shared_names(names: Iterable[Any]) -> Iterator[str]:
    """A sentence for each name that more than one trigger of a list has."""
    given = [name for name in names if name and is_name(name)]
    for name in dict.fromkeys(given):
        if given.count(name) > 1:
            yield (
                f"More than one trigger has the `name` '{name}'; only the last of "
                "them runs, so give each its own"
            )


def _entries(data: dict[str, Any], key: str) -> Iterator[tuple[str, Any]]:
    value = data.get(key)
    for i, entry in enumerate(value if isinstance(value, list) else ()):
        yield f"{key}[{i}]", entry


def _trigger_notes(place: str, entry: Any) -> Iterator[str]:
    kind = entry.get("type") if isinstance(entry, dict) else None
    own = _TRIGGER_KEYS.get(kind) if isinstance(kind, str) else None
    yield from slips(place, entry, _ENTRY_KEYS | {"prompt"} | (own or set()))
    if own is None:
        return
    options = entry.get("options")
    options = {**(options if isinstance(options, dict) else {}), **entry}
    if kind == "channel" and not options.get("channel"):
        yield (
            f"`{place}` is a channel trigger that names no `channel`, so nothing "
            "fires it; write for example `- {type: channel, channel: tasks}`"
        )


def _sandbox_notes(place: str, entry: Any) -> Iterator[str]:
    if not isinstance(entry, dict) or entry.get("name") != "sandbox":
        return
    options = entry.get("options")
    unused = [key for key in sandbox_profile.WITHOUT_EFFECT if key in (options or ())]
    if unused:
        yield (
            f"`{place}` sets {', '.join(unused)}, without effect: commands get every "
            "environment variable and the temporary folder of the system"
        )


def creature_notes(data: dict[str, Any], servers: Iterable[str] = ()) -> list[str]:
    """One sentence for each part of a config file that has no effect.

    ``servers`` are the names of the MCP servers that something describes.
    """
    notes = list(slips("", data, CREATURE_KEYS))
    for key, known in _BLOCK_KEYS.items():
        notes += slips(key, data.get(key), known)
    controller = data.get("controller")
    for key, why in _GONE.items():
        for place, block in ((key, data), (f"controller.{key}", controller)):
            if isinstance(block, dict) and key in block:
                notes.append(f"`{place}` has no effect any more: {why}")
    for key, known in _LIST_KEYS.items():
        for place, entry in _entries(data, key):
            notes += slips(place, entry, known)
    for place, entry in _entries(data, "tools"):
        if isinstance(entry, dict) and entry.get("doc"):
            notes.append(
                f"`{place}.doc` has no effect; put the text in "
                f"`prompts/tools/{entry.get('name')}.md` of the creature's folder"
            )
    for place, entry in _entries(data, "triggers"):
        notes += _trigger_notes(place, entry)
    notes += shared_names(
        entry.get("name")
        for _, entry in _entries(data, "triggers")
        if isinstance(entry, dict)
    )
    for place, entry in _entries(data, "plugins"):
        notes += _sandbox_notes(place, entry)
    for key in _NAMES:
        if (value := data.get(key)) and isinstance(value, dict):
            names = ", ".join(map(str, value))
            notes.append(
                f"`{key}` is a mapping, so only its names count; "
                f"write a list: `{key}: [{names}]`"
            )
    if (look := data.get("look")) and not named(look):
        notes.append(f"There is no look '{look}', so the creature gets one at random")
    listed = data.get("mcp_servers")
    if listed and not isinstance(listed, list):
        notes.append("`mcp_servers` is not a list, so it adds no server")
    known = list(servers)
    for place, entry in _entries(data, "mcp_servers"):
        if not isinstance(entry, dict) and entry not in known:
            notes.append(
                f"`{place}` adds no server; write for example "
                "`- {name: files, command: my-server}`"
            )
        elif not isinstance(entry, dict):
            continue
        elif not isinstance(entry.get("enabled", True), bool):
            notes.append(
                f"`{place}.enabled` is neither true nor false, so the server is on"
            )
        elif is_switch(entry) and entry["enabled"] and entry.get("name") not in known:
            notes.append(
                f"`{place}` turns on the server '{entry.get('name')}', which neither "
                "the settings of this computer nor another config describes"
            )
    return notes
