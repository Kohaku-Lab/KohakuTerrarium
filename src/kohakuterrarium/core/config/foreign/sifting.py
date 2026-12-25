"""Take the parts that may not be used out of a saved config, and put them back."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.core.config.foreign.parts import (
    MODEL,
    MODEL_KEYS,
    At,
    Part,
    parts_of,
)

# Whether a part, made of an entry, may be used by a creature of a folder.
Knows = Callable[[Part, Any, str], bool]


@dataclass(frozen=True)
class Left:
    """A part that was left out, with the ``entry`` it was made of."""

    part: Part
    entry: Any


def everything(_part: Part, _entry: Any, _folder: str) -> bool:
    """What a session of one's own may use."""
    return True


def sift(config: Mapping[str, Any], knows: Knows) -> tuple[dict[str, Any], list[Left]]:
    """``config`` with only what ``knows`` allows, and what that leaves out."""
    if knows is everything:
        return dict(config), []
    folder = str(config.get("agent_path") or "")
    left = []
    for part in parts_of(config):
        entry = _entry_at(config, part.place)
        if not knows(part, entry, folder):
            left.append(Left(part, entry))
    return _without(config, [one.part.place for one in left]), left


def put_back(config: dict[str, Any], left: Iterable[Left]) -> dict[str, Any]:
    """``config`` as it is saved: with the parts in it that were left out.

    What the user has set in the place of one meanwhile stays.
    """
    saved = dict(config)
    for one in left:
        match one.part.place:
            case (str() as key, int() as number):
                saved[key] = _with_entry(saved.get(key) or [], number, one.entry)
            case ("output", "named_outputs", name):
                output = dict(saved.get("output") or {})
                named = output.get("named_outputs") or {}
                output["named_outputs"] = {name: one.entry, **named}
                saved["output"] = output
            case ("input" | "output" as key,):
                now = saved.get(key) or {}
                if not now.get("module"):
                    named = {k: v for k, v in now.items() if k == "named_outputs"}
                    saved[key] = {**one.entry, **named}
            case ("history", "embedding"):
                saved["history"] = {"embedding": one.entry, **(saved["history"] or {})}
            case (key,) if key == MODEL:
                if not saved.get("base_url") and not saved.get("api_key_env"):
                    said = {k: v for k, v in one.entry.items() if not saved.get(k)}
                    saved.update(said)
            case (key,):
                saved[key] = saved.get(key) or one.entry
    return saved


def _entry_at(config: Mapping[str, Any], place: At) -> Any:
    if place == (MODEL,):
        return {key: config[key] for key in MODEL_KEYS if key in config}
    entry: Any = config
    for step in place:
        entry = entry[step]
    if place == ("output",):
        return {key: one for key, one in entry.items() if key != "named_outputs"}
    return entry


def _without(config: Mapping[str, Any], places: list[At]) -> dict[str, Any]:
    kept = dict(config)
    numbers: dict[str, set[int]] = {}
    for place in places:
        match place:
            case (str() as key, int() as number):
                numbers.setdefault(key, set()).add(number)
            case ("output", "named_outputs", name):
                output = kept["output"]
                named = {k: v for k, v in output["named_outputs"].items() if k != name}
                kept["output"] = {**output, "named_outputs": named}
            case ("output",):
                kept["output"] = {
                    "named_outputs": kept["output"].get("named_outputs") or {}
                }
            case ("history", "embedding"):
                history = kept["history"]
                kept["history"] = {k: v for k, v in history.items() if k != "embedding"}
            case (key,) if key == MODEL:
                for name in MODEL_KEYS:
                    kept.pop(name, None)
            case (key,):
                kept.pop(key, None)
    for key, out in numbers.items():
        kept[key] = [one for i, one in enumerate(kept[key]) if i not in out]
    return kept


def _with_entry(entries: list[Any], number: int, entry: Any) -> list[Any]:
    name = entry.get("name") if isinstance(entry, Mapping) else None
    has_it = any(
        one == entry or (name and isinstance(one, Mapping) and one.get("name") == name)
        for one in entries
    )
    return entries if has_it else [*entries[:number], entry, *entries[number:]]


__all__ = ["Knows", "Left", "everything", "put_back", "sift"]
