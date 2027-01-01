"""What a recipe entry must say for a creature to be built as it is now."""

from collections.abc import Mapping
from dataclasses import asdict, fields
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.check.notes import CONTROLLER_KEYS
from kohakuterrarium.core.config.creature_servers import completed
from kohakuterrarium.core.config.files import with_found_files
from kohakuterrarium.core.config.merge import merge_configs
from kohakuterrarium.core.config.serde import pack_agent_config
from kohakuterrarium.core.config.types import AgentConfig, SpawnConfig
from kohakuterrarium.core.output_wiring import OutputWiringEntry
from kohakuterrarium.llm.profiles.variations import parse_variation_selector
from kohakuterrarium.packages.resolve import package_ref
from kohakuterrarium.terrarium.recipe.written.own import OwnConfig
from kohakuterrarium.terrarium.spawn.budget import in_line

# Fields that say where a config comes from, or that are written another way.
_NOT_COMPARED = frozenset(
    "name agent_path package_config_refs config_place notes llm_is_picked spawn"
    " fallback_settings of_session"
    " system_prompt system_prompt_file prompt_context_files".split()
)
_KEYS = {"llm_profile": "llm", "class_name": "class", "config_name": "config"}
_NAMED_LISTS = ("tools", "subagents", "plugins", "triggers", "mcp_servers")
# The keys of these blocks belong together.
_BLOCKS = ("input", "output")
_SERVERS = "mcp_servers"
# Mappings a config may also write as something else, which is not merged.
_WHOLE_MAPPINGS = ("memory", "framework_hint_overrides")
# Every creature of a terrarium has it, see ``build_creature``.
_GIVEN_PLUGIN = "goal"
_WIRE = asdict(OutputWiringEntry(to="any"))


def config_differences(
    live: AgentConfig, own: OwnConfig, known_as: Mapping[str, str]
) -> dict[str, Any]:
    """The keys beside ``base_config`` that turn ``own`` into ``live``.

    ``known_as`` tells what the recipe calls a target of the output wiring. How many
    creatures may live below it is told by :func:`spawn_differences`.
    """
    now = _as_written(live, own.config.agent_path)
    before = _as_written(own.config, own.config.agent_path)
    now["output_wiring"] = [
        {**entry, "to": known_as.get(entry["to"], entry["to"])}
        for entry in now["output_wiring"]
    ]
    now[_SERVERS] = completed(before[_SERVERS], now[_SERVERS])
    if _GIVEN_PLUGIN not in before["default_plugins"]:
        now["default_plugins"] = [
            name for name in now["default_plugins"] if name != _GIVEN_PLUGIN
        ]

    changed: dict[str, Any] = {}
    controller: dict[str, Any] = {}
    dropped: list[str] = []
    for key, value in now.items():
        if value == before[key]:
            continue
        if key in CONTROLLER_KEYS:
            controller[key] = value
            continue
        written, stands_alone = _change(key, value, before[key])
        if written is not None:
            changed[key] = written
        if stands_alone:
            dropped.append(key)
    controller |= _options_of_the_pick(live)
    prompt = _prompt_change(live.system_prompt, own)
    if "prompt_mode" in prompt and own.config.prompt_context_files:
        dropped.append("prompt_context_files")
    result = {**({"controller": controller} if controller else {}), **prompt}
    result |= {key: _short(key, value) for key, value in changed.items()}
    if dropped and own.ref:
        result["no_inherit"] = dropped
    return result


def spawn_differences(
    live: SpawnConfig, own: SpawnConfig, above: SpawnConfig | None
) -> dict[str, Any]:
    """The ``spawn:`` block of a member whose creator has the limits ``above``."""
    given = own if above is None else in_line(own, above)
    return {
        key: value
        for key, value in asdict(live).items()
        if value != getattr(given, key)
        and (value is not None or getattr(own, key) is not None)
    }


def _change(key: str, now: Any, before: Any) -> tuple[Any, bool]:
    """What to write for ``key``, and whether the inherited value has to go."""
    if now is None or key in _BLOCKS:
        return now, True
    if key in _NAMED_LISTS:
        fresh = [entry for entry in now if entry not in before]
        if merge_configs({key: before}, {key: fresh})[key] == now:
            return _switches(fresh, before) if key == _SERVERS else fresh, False
        return now or None, True
    if isinstance(now, dict) and isinstance(before, dict):
        if before.keys() - now.keys():
            return now, True
        if key not in _WHOLE_MAPPINGS:
            changed = {k: v for k, v in now.items() if k not in before}
            changed |= {k: v for k, v in now.items() if k in before and v != before[k]}
            return changed, False
    return now, False


def _switches(fresh: list[Any], before: list[Any]) -> list[Any]:
    """``fresh``, with only the switch of a server that ``before`` describes the same."""
    known = {one.get("name"): one for one in before}
    found = []
    for one in fresh:
        there = known.get(one.get("name"))
        if there is not None and {**there, "enabled": one.get("enabled")} == one:
            one = {"name": one["name"], "enabled": one["enabled"]}
        found.append(one)
    return found


def _options_of_the_pick(live: AgentConfig) -> dict[str, Any]:
    """Take back the options a config states where the user picked others.

    In a config the stated options win over those of the selector.
    """
    if not live.llm_is_picked or not live.llm_profile:
        return {}
    picked = parse_variation_selector(live.llm_profile)[1]
    kept = {k: v for k, v in live.variation_selections.items() if k not in picked}
    given: dict[str, Any] = {}
    if kept != live.variation_selections:
        given["variation_selections"] = kept
    if picked and live.variation:
        given["variation"] = ""
    return given


def _prompt_change(prompt: str, own: OwnConfig) -> dict[str, str]:
    if prompt == own.config.system_prompt:
        return {}
    if not own.kept_prompt:
        return {"system_prompt": prompt}
    before = f"{own.kept_prompt}\n\n"
    if len(prompt) > len(before) and prompt.startswith(before):
        return {"system_prompt": prompt[len(before) :]}
    return {"prompt_mode": "replace", "system_prompt": prompt}


def _as_written(config: AgentConfig, folder: Path | None) -> dict[str, Any]:
    """Every compared field under its key, in the shape a file in ``folder`` has."""
    packed = pack_agent_config(config)
    data = {
        _KEYS.get(field.name, field.name): packed[field.name]
        for field in fields(AgentConfig)
        if field.name not in _NOT_COMPARED
    }
    for key in ("tools", "subagents", "triggers"):
        data[key] = [_entry(one, drop_type=key != "triggers") for one in data[key]]
    data["plugins"] = [
        {"name": one} if isinstance(one, str) else one for one in data["plugins"]
    ]
    data["input"] = _entry(data["input"])
    data["output"] = _entry(data["output"])
    if named := data["output"].get("named_outputs"):
        data["output"]["named_outputs"] = {k: _entry(v) for k, v in named.items()}
    data["output_wiring"] = [
        {k: v for k, v in one.items() if k == "to" or v != _WIRE[k]}
        for one in data["output_wiring"]
    ]
    read_from = config.agent_path
    if read_from is not None and read_from.resolve() != folder:
        data = with_found_files(data, [read_from], keep_own=False)
    return _with_packaged_modules(data)


def _entry(data: dict[str, Any], *, drop_type: bool = False) -> dict[str, Any]:
    """One entry of a config without what it leaves open."""
    return {
        _KEYS.get(key, key): value
        for key, value in data.items()
        if value is not None
        and not (key in ("options", "named_outputs") and not value)
        and not (key == "interactive" and not value)
        and not (drop_type and key == "type" and value == "builtin")
    }


def _with_packaged_modules(data: Any) -> Any:
    """``data`` with the modules that lie in an installed package named by it."""
    if isinstance(data, list):
        return [_with_packaged_modules(one) for one in data]
    if not isinstance(data, dict):
        return data
    result = {key: _with_packaged_modules(value) for key, value in data.items()}
    module = result.get("module")
    if isinstance(module, str) and Path(module).is_absolute():
        ref = package_ref(Path(module))
        if ref is not None and not ref.startswith("@/"):
            result["module"] = ref
    return result


def _short(key: str, value: Any) -> Any:
    """Entries that say only a name, or only whom they go to, as that text."""
    only = {"tools": "name", "subagents": "name", "plugins": "name"}
    only["output_wiring"] = "to"
    if key not in only:
        return value
    return [
        one[only[key]] if isinstance(one, dict) and [*one] == [only[key]] else one
        for one in value
    ]


__all__ = ["config_differences", "spawn_differences"]
