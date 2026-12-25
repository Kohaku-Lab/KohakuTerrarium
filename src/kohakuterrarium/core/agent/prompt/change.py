"""The difference between what the model was told and what holds now, and its words."""

import json
from dataclasses import dataclass, field, replace
from typing import Any

from kohakuterrarium.core.conversation.sent_prompt import PROMPT, SentPrompt, Told
from kohakuterrarium.core.slips.model import Slip
from kohakuterrarium.prompt.aggregator import TURNED_OFF
from kohakuterrarium.prompt.sections import BASE, WHOLE, Section, compose

_HEAD = (
    "[Your system prompt changed. Each part below is new or replaces the one with the "
    "same heading, also in earlier changes like this.]"
)
_LIST_HEAD = "[Of a list, only the entries named here changed.]"
_BASE_HEAD = "[The opening of your system prompt now reads:]"
_END = "[End of the change to your system prompt]"
# Parts about one tool, which the lines on tools already speak for.
_OF_TOOLS = ("guidance:", "function:", "doc:")


@dataclass(slots=True)
class PromptChange:
    """What the model has not heard yet.

    ``new`` are the sections it reads in full, ``back`` those that are again as in
    the sent prompt, ``gone`` those that ended. ``tools`` are schemas it did not
    have; ``off`` is every name it has a schema of and may not call. ``anew`` tells
    how a tool differs from the schema that the requests carry, which is ``former``.
    """

    new: list[Section] = field(default_factory=list)
    back: list[Section] = field(default_factory=list)
    gone: dict[str, str] = field(default_factory=dict)
    tools: list[dict[str, Any]] = field(default_factory=list)
    off: set[str] = field(default_factory=set)
    was_off: set[str] = field(default_factory=set)
    anew: dict[str, dict[str, Any]] = field(default_factory=dict)
    schemas: dict[str, str] = field(default_factory=dict)
    former: dict[str, dict[str, Any]] = field(default_factory=dict)

    def __bool__(self) -> bool:
        told = self.new or self.back or self.gone or self.tools or self.anew
        return bool(told) or self.off != self.was_off

    @property
    def replaced(self) -> bool:
        """Whether another prompt stands instead of the whole one, or no longer does."""
        return WHOLE in self.gone or any(
            one.key == WHOLE for one in (*self.new, *self.back)
        )

    def slip(self, record: SentPrompt, turned_off: set[str]) -> Slip:
        """The addition that tells it; ``turned_off`` are the tools a section names."""
        states: dict[str, Any] = {
            one.key: [one.digest, one.label] for one in (*self.new, *self.back)
        }
        meta = {
            "of": record.id,
            "sections": states | dict.fromkeys(self.gone),
            "tools": self.tools,
            "off": sorted(self.off),
            "schemas": self.schemas,
            "former": self.former,
        }
        return Slip(self.text(turned_off), PROMPT, PROMPT, meta=meta)

    def text(self, turned_off: set[str] = frozenset()) -> str:
        """What the model reads."""
        lines: list[str] = []
        opening = [one for one in self.new if one.key == BASE]
        others = [one for one in self.new if one.key != BASE]
        for one in opening:
            lines += [_BASE_HEAD, one.text.strip()]
        if others:
            told = [replace(one, text=one.plain) for one in others]
            lines.append(_HEAD)
            if any(one.group for one in others):
                lines.append(_LIST_HEAD)
            lines.append(compose(told).strip())
        if self.new:
            lines.append(_END)
        again = self.was_off - self.off
        if back := _labels({one.key: one.label for one in self.back}, again):
            lines.append(f"[Again as in your system prompt: {back}.]")
        gone = dict(self.gone)
        if again:
            gone.pop(TURNED_OFF, None)
        if gone := _labels(gone, self.off):
            lines.append(f"[No longer part of your system prompt: {gone}.]")
        if self.tools:
            names = _names(tool["name"] for tool in self.tools)
            lines.append(f"[You have new tools: {names}.]")
        for name, difference in self.anew.items():
            says = json.dumps(difference, ensure_ascii=False, default=str)
            lines.append(
                f"[The tool `{name}` now differs from its schema only in: {says}]"
                if difference
                else f"[The tool `{name}` is again as in its schema.]"
            )
        if again:
            lines.append(f"[You can call these tools again: {_names(again)}.]")
        if off := self.off - self.was_off - turned_off:
            lines.append(f"[You cannot call these tools now: {_names(off)}.]")
        return "\n\n".join(lines)


def section_change(now: list[Section], record: SentPrompt, told: Told) -> PromptChange:
    """What of the sections ``now`` the model does not know."""
    first = {key: mark for key, mark, _ in record.sections}
    change = PromptChange(was_off=set(told.off))
    for one in now:
        known = told.sections.get(one.key)
        if known is not None and known[0] == one.digest:
            continue
        same = first.get(one.key) == one.digest
        (change.back if same else change.new).append(one)
    present = {one.key for one in now}
    change.gone = {
        key: state[1]
        for key, state in told.sections.items()
        if state is not None and key not in present
    }
    return change


def names_turned_off(sections: list[Section]) -> bool:
    """Whether a section names the tools that a user turned off."""
    return any(one.key == TURNED_OFF for one in sections)


def _labels(states: dict[str, str], tools: set[str]) -> str:
    """The labels of ``states`` without those that speak of one of ``tools``."""
    named = [
        label
        for key, label in states.items()
        if not (key.startswith(_OF_TOOLS) and key.partition(":")[2] in tools)
    ]
    return "; ".join(f'"{label}"' for label in named)


def _names(tools: Any) -> str:
    return ", ".join(f"`{name}`" for name in sorted(tools))
