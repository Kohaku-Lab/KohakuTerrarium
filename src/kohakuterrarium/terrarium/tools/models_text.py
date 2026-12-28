"""Render the models that a creature may name for a new one."""

from collections import Counter

from kohakuterrarium.llm.profiles.efforts import REASONING_GROUPS
from kohakuterrarium.llm.presets.usable import UsableModel, near_usable

ALL = "all"
_NOBODY = (
    "No provider has a key or sign-in here; the user adds one under Settings > Models."
)
_ALSO_YOURS = "Your own, {name}, is not one of them: leave llm out to pass it on."


def models_sections(
    usable: list[UsableModel],
    elsewhere: dict[str, list[UsableModel] | str],
    words: str,
    own: str,
) -> list[str]:
    """One section for the models here and one for each other machine.

    ``words`` keeps those whose selector has every one of them; without any it is a
    first choice. ``own`` is the selector of the creature that asks.
    """
    wanted = [] if words.strip().lower() == ALL else words.lower().split()
    here = _listed(usable, wanted, own)
    if own and own.partition("@")[0] not in {one.selector for one in usable}:
        here.append(_ALSO_YOURS.format(name=own))
    title = "## Models for llm" + (" on your machine" if elsewhere else "")
    sections = ["\n".join([title, *here])]
    for machine, models in elsewhere.items():
        if isinstance(models, str):
            lines = [f"Not known: {models}"]
        elif _alike(models, usable):
            lines = ["The same as on yours."]
        else:
            lines = _listed(models, wanted, "")
        sections.append("\n".join([f"## Models for llm on {machine}", *lines]))
    return sections


def _alike(first: list[UsableModel], second: list[UsableModel]) -> bool:
    known = {one.selector: one for one in second}
    return len(first) == len(second) and all(
        one.selector in known and one.fits_like(known[one.selector]) for one in first
    )


def _listed(usable: list[UsableModel], wanted: list[str], own: str) -> list[str]:
    if not usable:
        return [_NOBODY]
    base, _, options = own.partition("@")
    fits = [one for one in usable if all(w in one.selector.lower() for w in wanted)]
    if not fits:
        near = ", ".join(near_usable(" ".join(wanted), usable))
        asked = " and ".join(map(repr, wanted))
        none = f"None of {len(usable)} has {asked} in its name."
        return [f"{none} Closest: {near}." if near else none]
    shown = fits if wanted else [o for o in fits if o.front or o.selector == base]
    lines = [_how(shown)] if any(one.options for one in shown) else []
    for one in shown:
        notes = [f"yours, @{options}" if options else "yours"] * (one.selector == base)
        notes += ["run by another program"] * one.outside
        lines.append(f"- {one.written}" + f" ({'; '.join(notes)})" * bool(notes))
    more = Counter(one.provider for one in fits if one not in shown)
    if more:
        counts = ", ".join(f"{number} more of {name}" for name, number in more.items())
        lines.append(f"And {counts}: models={next(iter(more))!r} lists such.")
    return lines


def _how(shown: list[UsableModel]) -> str:
    one = next(one for one in shown if one.options)
    group = next((g for g in REASONING_GROUPS if g in one.options), "")
    group = group or next(iter(one.options))
    names = one.options[group]
    example = f"{one.selector}@{group}={names[len(names) // 2]}"
    return f"What is in brackets is optional, one value for each: {example}"


__all__ = ["ALL", "models_sections"]
