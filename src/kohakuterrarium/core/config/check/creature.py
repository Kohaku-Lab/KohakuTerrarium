"""What in a creature config cannot be read."""

from collections.abc import Callable, Iterator
from os import PathLike
from typing import Any

from kohakuterrarium.core.config.check.limits import (
    MODEL_KEYS,
    compact_mistakes,
    model_mistakes,
)
from kohakuterrarium.core.output_wiring import parse_wiring_entry
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.utils.wording.config_values import (
    A_LIST,
    A_MAPPING,
    A_NAME,
    at_place,
    is_name,
    wrong_kind,
    wrong_list,
)

_EXAMPLES = {
    "controller": "controller: {llm: my-model}",
    "input": "input: {type: cli}",
    "output": "output: {type: stdout}",
    "memory": "memory: {enabled: true}",
    "history": "history: {embedding: {provider: auto}}",
    "variation_selections": "variation_selections: {reasoning: high}",
    "prompt_context_files": "prompt_context_files: {rules: rules.md}",
    "framework_hints": 'framework_hints: {framework.output_model: ""}',
    "framework_hint_overrides": 'framework_hint_overrides: {framework.output_model: ""}',
    "triggers": "triggers: [{type: timer, interval: 60}]",
    "tools": "tools: [read, bash]",
    "subagents": "subagents: [explore]",
    "plugins": "plugins: [budget]",
    "default_plugins": "default_plugins: [auto-compact]",
    "mcp_servers": "mcp_servers: [{name: files, command: my-server}]",
    "skills": 'skills: ["*"]',
    "disable_provider_tools": "disable_provider_tools: [image_gen]",
    "output_wiring": "output_wiring: [{to: reviewer}]",
}
_ENTRY_EXAMPLES = {
    "triggers": "- {type: timer, interval: 60}",
    "tools": "- {name: bash, timeout: 60}",
    "subagents": "- {name: explore}",
    "plugins": "- {name: budget}",
}
# Trigger types that a name alone cannot stand for: what each needs, and an example.
TRIGGERS_WITH_NEEDS = {
    "schedule": ("a time", "- {type: schedule, daily_at: '09:00', prompt: Look}"),
    "happening": (
        "`what`",
        "- {type: happening, what: charging, prompt: Look at the results}",
    ),
    "channel": ("`channel`", "- {type: channel, channel: tasks}"),
    "custom": (
        "`module` and `class`",
        "- {type: custom, module: ./triggers.py, class: MyTrigger}",
    ),
    "package": ("`name`", "- {type: package, name: my-trigger}"),
}

Mistakes = Iterator[str]


def _as_mapping(key: str, value: Any) -> Mistakes:
    """``value`` where a mapping, or a list of pairs, is read."""
    try:
        dict(value)
    except (TypeError, ValueError):
        yield wrong_kind(key, value, A_MAPPING, _EXAMPLES.get(key, ""))


def _strictly_mapping(key: str, value: Any) -> Mistakes:
    if not isinstance(value, dict):
        yield wrong_kind(key, value, A_MAPPING, _EXAMPLES.get(key, ""))


def _listed(key: str, value: Any) -> Mistakes:
    """``value`` where the entries of a list, or the names in a text, are read."""
    if not isinstance(value, (list, str, dict)):
        yield wrong_kind(key, value, A_LIST, _EXAMPLES[key])


def _entries(key: str, value: Any) -> Mistakes:
    """The entries of a list whose items are mappings."""
    wanted = "a name or a mapping"
    for i, entry in enumerate(value if isinstance(value, list) else ()):
        if isinstance(entry, str):
            continue
        if not isinstance(entry, dict):
            yield wrong_kind(f"{key}[{i}]", entry, wanted, _ENTRY_EXAMPLES[key])
        elif not is_name(entry.get("name")) and key != "triggers":
            if key != "plugins" or entry["name"]:
                yield wrong_kind(f"{key}[{i}].name", entry["name"], A_NAME)


def _strict_list(key: str, value: Any) -> Mistakes:
    if isinstance(value, list) or value in ("", {}):
        yield from _entries(key, value)
    else:
        yield wrong_kind(key, value, A_LIST, _EXAMPLES[key])


def needs_more(entry: Any) -> str:
    """What is missing beside the name of a trigger that cannot stand alone."""
    if not isinstance(entry, str) or entry not in TRIGGERS_WITH_NEEDS:
        return ""
    needs, example = TRIGGERS_WITH_NEEDS[entry]
    return (
        f"only the name {entry!r}, and a {entry} trigger needs {needs}; "
        f"write for example `{example}`"
    )


def _triggers(key: str, value: Any) -> Mistakes:
    yield from _strict_list(key, value)
    for i, entry in enumerate(value if isinstance(value, list) else ()):
        if said := needs_more(entry):
            yield f"`{key}[{i}]` is {said}"
        elif entry == "":
            yield f"`{key}[{i}]` is empty; write for example `{_ENTRY_EXAMPLES[key]}`"


def _named_entries(key: str, value: Any) -> Mistakes:
    if isinstance(value, dict) and not all(isinstance(name, str) for name in value):
        yield wrong_kind(key, value, A_LIST, _EXAMPLES[key])
    yield from _listed(key, value)
    yield from _entries(key, value)


def _plugin_packs(key: str, value: Any) -> Mistakes:
    yield from _listed(key, value)
    for i, entry in enumerate(value if isinstance(value, list) else ()):
        if not is_name(entry):
            yield wrong_kind(f"{key}[{i}]", entry, A_NAME, _EXAMPLES[key])


def _output(key: str, value: Any) -> Mistakes:
    yield from _strictly_mapping(key, value)
    named = value.get("named_outputs") if isinstance(value, dict) else None
    if named is None:
        return
    example = "named_outputs: {log: {type: stdout}}"
    if not isinstance(named, dict):
        yield wrong_kind(f"{key}.named_outputs", named, A_MAPPING, example)
        return
    for name, item in named.items():
        if item is not None and not isinstance(item, dict):
            place = f"{key}.named_outputs.{name}"
            yield wrong_kind(place, item, A_MAPPING, example)


def _controller(key: str, value: Any) -> Mistakes:
    yield from _strictly_mapping(key, value)
    if not isinstance(value, dict):
        return
    for name in MODEL_KEYS:
        if (given := value.get(name)) is not None:
            yield from model_mistakes(f"{key}.{name}", given)
    chosen = value.get("variation_selections")
    if chosen and not isinstance(chosen, dict):
        example = _EXAMPLES["variation_selections"]
        yield wrong_kind(f"{key}.variation_selections", chosen, A_MAPPING, example)


def _memory(key: str, value: Any) -> Mistakes:
    if not isinstance(value, bool):
        yield from _as_mapping(key, value or {})


def _context_files(key: str, value: Any) -> Mistakes:
    yield from _strictly_mapping(key, value)
    for name, path in value.items() if isinstance(value, dict) else ():
        if not isinstance(path, (str, PathLike)):
            yield wrong_kind(f"{key}.{name}", path, "the path of a file")


def _file(key: str, value: Any) -> Mistakes:
    if not isinstance(value, (str, PathLike)):
        yield wrong_kind(key, value, "the path of a file", f"{key}: system.md")


def _base(key: str, value: Any) -> Mistakes:
    if not isinstance(value, str):
        wanted = "the folder of another creature"
        yield wrong_kind(key, value, wanted, f'{key}: "@kt-biome/creatures/general"')


def _whole_number(key: str, value: Any) -> Mistakes:
    try:
        int(value)
    except (TypeError, ValueError, OverflowError):
        yield wrong_kind(key, value, "a whole number", f"{key}: 4096")


def _output_wiring(key: str, value: Any) -> Mistakes:
    if not isinstance(value, list):
        yield wrong_kind(key, value, A_LIST, _EXAMPLES[key])
        return
    for i, entry in enumerate(value):
        try:
            parse_wiring_entry(entry)
        except ValueError as exc:
            yield f"`{key}[{i}]`: {exc}"


def _look(key: str, value: Any) -> Mistakes:
    if not isinstance(value, str):
        yield wrong_kind(key, value, A_NAME, f"{key}: jade")


Rule = Callable[[str, Any], Mistakes]


def _if_set(rule: Rule) -> Rule:
    """``rule`` where anything that counts as empty is no mistake."""
    return lambda key, value: rule(key, value) if value else iter(())


# An empty key (null) is always as if it were not there.
_RULES: dict[str, Rule] = {
    "base_config": _if_set(_base),
    "system_prompt_file": _if_set(_file),
    "look": _if_set(_look),
    "controller": _controller,
    **dict.fromkeys(MODEL_KEYS, model_mistakes),
    "compact": compact_mistakes,
    "input": _strictly_mapping,
    "output": _output,
    "triggers": _triggers,
    "tools": _strict_list,
    "subagents": _named_entries,
    "plugins": _if_set(_named_entries),
    "default_plugins": _if_set(_plugin_packs),
    "mcp_servers": _if_set(_listed),
    "skills": _if_set(_listed),
    "disable_provider_tools": _if_set(_listed),
    "memory": _memory,
    "history": _if_set(_as_mapping),
    "framework_hint_overrides": _if_set(_as_mapping),
    "framework_hints": _if_set(_as_mapping),
    "variation_selections": _if_set(_strictly_mapping),
    "prompt_context_files": _if_set(_context_files),
    "skill_index_budget_bytes": _whole_number,
    "output_wiring": _output_wiring,
}


def _unread(key: str, data: dict[str, Any]) -> bool:
    """Whether another key of ``data`` is read instead of ``key``."""
    if key == "framework_hints":
        return bool(data.get("framework_hint_overrides"))
    controller = data.get("controller")
    return key in ("variation_selections", *MODEL_KEYS) and key in (
        controller if isinstance(controller, dict) else ()
    )


def _mistakes(data: dict[str, Any], *keys: str) -> Iterator[tuple[str, str]]:
    """Each key of ``data`` that cannot be read, with a sentence."""
    for key in keys or _RULES:
        value = data.get(key)
        if value is not None and not _unread(key, data):
            yield from ((key, said) for said in _RULES[key](key, value))


def check_paths(data: dict[str, Any]) -> None:
    """Raise ConfigError when a file names another one by something else than a text."""
    for _key, said in _mistakes(data, "base_config", "system_prompt_file"):
        raise ConfigError(said)


def check_not_inherited(dropped: Any) -> None:
    """Raise ConfigError when ``no_inherit`` cannot name the keys to drop."""
    names = dropped if isinstance(dropped, (list, str, dict)) else [[]]
    if dropped is not None and not all(map(is_name, names)):
        example = "no_inherit: [tools, plugins]"
        raise ConfigError(
            wrong_list("no_inherit", dropped, "a list of keys", example, A_NAME)
        )


def check_creature(
    merged: dict[str, Any], layers: list[tuple[str, dict[str, Any]]]
) -> None:
    """Raise ConfigError for the first part of ``merged`` that cannot be read.

    ``layers`` are the files it was merged from, the creature's own first; the
    sentence names the file that holds the mistake.
    """
    for key, said in _mistakes(merged):
        for place, data in layers:
            for _key, there in _mistakes(data, key):
                raise at_place(place, there)
        raise ConfigError(said)
