"""What a user changed on a model that KT or a package ships.

Stored as ``{"changes": {...}, "removed": [[...], ...]}``: the values that differ,
nested like the preset, and the paths of what the preset no longer has.
"""

from copy import deepcopy
from typing import Any

from kohakuterrarium.llm.profiles.types import LLMPreset

CHANGES = "changes"
REMOVED = "removed"


def is_changes(body: dict[str, Any]) -> bool:
    """Whether a stored entry holds differences and not a model of its own."""
    return not isinstance(body.get("model"), str) and isinstance(
        body.get(CHANGES), dict
    )


def _fields(preset: LLMPreset) -> dict[str, Any]:
    data = preset.to_dict()
    data.pop("provider", None)
    return data


def _differences(
    shipped: dict[str, Any], mine: dict[str, Any], path: list[str]
) -> tuple[dict[str, Any], list[list[str]]]:
    changed: dict[str, Any] = {}
    removed = [[*path, key] for key in shipped if key not in mine]
    for key, value in mine.items():
        if key not in shipped:
            changed[key] = deepcopy(value)
            continue
        old = shipped[key]
        if isinstance(value, dict) and isinstance(old, dict):
            inner, gone = _differences(old, value, [*path, key])
            removed += gone
            if inner:
                changed[key] = inner
        elif value != old:
            changed[key] = deepcopy(value)
    return changed, removed


def changes_of(shipped: LLMPreset, mine: LLMPreset) -> dict[str, Any] | None:
    """The stored differences of ``mine``, ``None`` when there are none."""
    changed, removed = _differences(_fields(shipped), _fields(mine), [])
    if not changed and not removed:
        return None
    return {CHANGES: changed, **({REMOVED: removed} if removed else {})}


def _lay_over(target: dict[str, Any], changed: dict[str, Any]) -> None:
    for key, value in changed.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            _lay_over(target[key], value)
        else:
            target[key] = deepcopy(value)


def _remove(target: Any, path: Any) -> None:
    if not isinstance(path, list) or not path:
        return
    for key in path[:-1]:
        target = target.get(key) if isinstance(target, dict) else None
    if isinstance(target, dict):
        target.pop(path[-1], None)


def with_changes(shipped: LLMPreset, body: dict[str, Any]) -> LLMPreset:
    """``shipped`` as the user has it, with the stored differences of ``body``."""
    data = deepcopy(_fields(shipped))
    removed = body.get(REMOVED)
    for path in removed if isinstance(removed, list) else []:
        _remove(data, path)
    _lay_over(data, body[CHANGES])
    preset = LLMPreset.from_dict(shipped.name, data)
    preset.provider = shipped.provider
    preset.changes = {key: body[key] for key in (CHANGES, REMOVED) if key in body}
    return preset


__all__ = ["CHANGES", "REMOVED", "changes_of", "is_changes", "with_changes"]
