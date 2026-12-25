"""Who reads a channel message at once: in words, and as the fields of a form."""

from collections.abc import Mapping
from dataclasses import asdict
from typing import Any

from kohakuterrarium.core.config.attention import (
    ADDRESSED,
    EVERYONE,
    NAMED,
    AttentionRule,
    check_attention_value,
)
from kohakuterrarium.terminal.ktui.words import say

MODES = {
    ADDRESSED: "those it is for",
    EVERYONE: "everyone",
    NAMED: "only who is named",
}
AS_BEFORE = ""
_NUMBERS = {
    "quiet_seconds": ("Quiet for", "seconds without a message, then the others read"),
    "messages": ("Or after", "messages that wait"),
    "pause_seconds": ("Not sooner than", "seconds after such a reading before"),
    "active_turns": (
        "In the conversation",
        "turns since it wrote there; a message of yours is for those",
    ),
}


def mode_words(mode: str) -> str:
    return say(MODES[mode])


def general(told: Mapping[str, Any] | None) -> dict[str, Any]:
    """The settings of KT, or the defaults from a server that does not say them."""
    return dict(told or asdict(AttentionRule()))


def fields(rule: Mapping[str, Any], above: Mapping[str, Any] | None) -> list[dict]:
    """``rule`` as form fields. What it leaves out holds as ``above`` says, and an empty
    field stands for that; without ``above`` every field has a value."""
    options = [{"label": mode_words(mode), "value": mode} for mode in MODES]
    if above is not None:
        same = say("as set for all: {mode}", mode=mode_words(above["mode"]))
        options.insert(0, {"label": same, "value": AS_BEFORE})
    found = [
        {
            "name": "mode",
            "label": say("Read it at once"),
            "control": "select",
            "options": options,
            "value": rule.get("mode") or AS_BEFORE,
            "hint": say("the others get it too and read it later, together"),
        }
    ]

    def reads_later(values: Mapping[str, str]) -> bool:
        mode = values.get("mode") or (above or rule).get("mode")
        return mode == ADDRESSED

    for name, (label, hint) in _NUMBERS.items():
        said = say(hint)
        if above is not None:
            said += " · " + say("empty: {n}", n=f"{above[name]:g}")
        value = rule.get(name)
        found.append(
            {
                "name": name,
                "label": say(label),
                "value": "" if value is None else f"{value:g}",
                "hint": said,
                "when": reads_later,
            }
        )
    return found


def changed(before: list[dict], values: Mapping[str, str]) -> dict[str, Any]:
    """The fields that are not what they were; ``None`` for one that was emptied."""
    new = {}
    for field in before:
        name = field["name"]
        value = str(values.get(name, field["value"])).strip()
        if value != field["value"]:
            new[name] = _value(name, value)
    return new


def _value(name: str, text: str) -> Any:
    if not text:
        return None
    number: Any = text
    if name != "mode":
        try:
            number = float(text)
            number = int(number) if number.is_integer() else number
        except ValueError:
            pass
    return check_attention_value(name, number)


def in_words(rule: Mapping[str, Any]) -> str:
    """One line about a whole rule."""
    said = mode_words(rule["mode"])
    if rule["mode"] != ADDRESSED:
        return said
    later = say(
        "the others after {seconds} quiet seconds or {n} messages",
        seconds=f"{rule['quiet_seconds']:g}",
        n=rule["messages"],
    )
    return f"{said} · {later}"
