"""What a model is called on the screen, with the options chosen for it, in the room there is."""

from typing import Any

from rich.cells import cell_len

from kohakuterrarium.llm.profiles.context import (
    context_size_or_none,
    format_context_size,
)
from kohakuterrarium.terminal.ktui.words import say

_TITLES = {
    "reasoning": "Reasoning",
    "effort": "Effort",
    "speed": "Speed",
    "mode": "Mode",
    "thinking": "Thinking",
    "cache": "Cache",
    # the names other programs have for the same
    "reasoning_effort": "Effort",
    "thought_level": "Thinking",
}
_CONTEXT = "context"
_END = 12
# A name cut to less says nothing.
_LEAST = 8


def model_name(selector: str, presets: list[dict[str, Any]]) -> str:
    """A model's own name without its options, and ``provider/name`` only when another
    provider that can be used has one of the same name."""
    base = selector.partition("@")[0]
    provider, slash, name = base.partition("/")
    if not slash:
        return base
    another = any(
        preset.get("name") == name
        and _provider_of(preset) != provider
        and preset.get("available", True)
        for preset in presets
    )
    return base if another else name


def option_words(selector: str, presets: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """The title and the value of each option in ``selector``, without those that the model
    has anyway."""
    base, _, options = selector.partition("@")
    provider, _, name = base.partition("/")
    preset = next(
        (p for p in presets if p.get("name") == name and _provider_of(p) == provider),
        {},
    )
    groups = preset.get("variation_groups") or {}
    words = []
    for part in filter(None, map(str.strip, options.split(","))):
        # an option without a group is named by itself
        group, _, option = part.rpartition("=")
        size = context_size_or_none(option) if group == _CONTEXT else None
        if size and group not in groups:
            if size != preset.get("max_context"):
                words.append((say("Context"), format_context_size(size)))
        elif not _is_usual(preset, groups.get(group) or {}, option):
            title = _TITLES.get(group)
            words.append((say(title) if title else group.replace("_", " "), option))
    return words


def called(selector: str, presets: list[dict[str, Any]]) -> str:
    """The model and its options in one line."""
    return _lines(selector, presets)[0]


def called_in(
    room: int, selector: str, presets: list[dict[str, Any]], beside: str = ""
) -> str:
    """The model and ``beside`` in ``room`` cells: the options give way first, then
    ``beside``, then what stands before the name, then its middle."""
    lines = _lines(selector, presets)
    offers = [" · ".join(filter(None, (line, beside))) for line in lines]
    name = lines[-1]
    offers += [name, name.rpartition("/")[2]]
    for offer in offers:
        if cell_len(offer) <= room:
            return offer
    return _cut(offers[-1], room) if room >= _LEAST else ""


def _lines(selector: str, presets: list[dict[str, Any]]) -> list[str]:
    """The model with its options, with their values alone, and without."""
    name = model_name(selector, presets)
    words = option_words(selector, presets)
    if not words:
        return [name]
    whole = [f"{title} {value}".strip() for title, value in words]
    values = [value for _, value in words]
    return [" · ".join((name, *whole)), " · ".join((name, *values)), name]


def _cut(name: str, room: int) -> str:
    end = name[-min(_END, room // 2) :]
    signs = [at for at, sign in enumerate(end) if sign in "-.:_"]
    end = end[signs[0] :] if signs else end
    return f"{name[: room - len(end) - 1]}…{end}"


def _is_usual(preset: dict[str, Any], options: dict[str, Any], option: str) -> bool:
    """Whether the model does what ``option`` says without being told."""
    wants = options.get(option)
    paths = {path for patch in options.values() for path in patch or {}}
    if not wants or not paths:
        return False
    return all(
        (
            _at(preset, path) == wants[path]
            if path in wants
            else _at(preset, path) in (None, "")
        )
        for path in paths
    )


def _at(preset: dict[str, Any], path: str) -> Any:
    node: Any = preset
    for key in path.split("."):
        node = node.get(key) if isinstance(node, dict) else None
    return node


def _provider_of(preset: dict[str, Any]) -> str:
    return preset.get("provider") or preset.get("login_provider") or ""


__all__ = ["called", "called_in", "model_name", "option_words"]
