"""When a creature reads a channel message: at once or later, as settings say it.

The same block stands in the settings of KT, at a channel and at a creature. What one
of them leaves out comes from the one before it.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, fields, replace
from typing import Any

from kohakuterrarium.errors import ConfigError

# Those a message is for read it at once, the others later.
ADDRESSED = "addressed"
# Every message is read at once.
EVERYONE = "everyone"
# At once only when named; without that the message waits for another turn.
NAMED = "named"
MODES = (ADDRESSED, EVERYONE, NAMED)

MEMBERS = "members"
CHANGED_AT = "changed_at"


@dataclass(frozen=True)
class AttentionRule:
    """How the messages of a channel are read.

    One that is read later is read when the channel has been quiet for
    ``quiet_seconds`` or ``messages`` wait, but not sooner than ``pause_seconds`` after
    the last such reading. A message of the user is for those who wrote in the channel
    within their last ``active_turns`` turns.
    """

    mode: str = ADDRESSED
    quiet_seconds: float = 60
    messages: int = 10
    pause_seconds: float = 180
    active_turns: int = 3

    def with_block(self, block: Mapping[str, Any] | None) -> "AttentionRule":
        """This rule with what ``block`` says instead."""
        said = {key: value for key, value in (block or {}).items() if key in RULE_KEYS}
        return replace(self, **said) if said else self


RULE_KEYS = tuple(field.name for field in fields(AttentionRule))
_WHOLE = ("messages", "active_turns")


def check_attention_value(key: str, value: Any, place: str = "attention") -> Any:
    """``value`` when a field of :class:`AttentionRule` may hold it, else ConfigError."""
    if key == "mode":
        wanted, valid = f"one of {', '.join(MODES)}", value in MODES
    elif key in _WHOLE:
        least = 1 if key == "messages" else 0
        wanted = f"a whole number from {least}"
        valid = type(value) is int and value >= least
    else:
        wanted = "a number of seconds from 0"
        valid = type(value) in (int, float) and 0 <= value < float("inf")
    if not valid:
        raise ConfigError(f"{place}.{key} must be {wanted}, got {value!r}")
    return value


def rule_block(raw: Any, place: str = "attention") -> dict[str, Any]:
    """What ``raw`` says of a rule: a mode alone, or some fields; ``None`` leaves one out."""
    if isinstance(raw, str):
        raw = {"mode": raw}
    if raw is None:
        return {}
    if not isinstance(raw, Mapping):
        raise ConfigError(f"{place} must be a mode or a mapping, got {raw!r}")
    if unknown := sorted(map(str, set(raw) - {*RULE_KEYS})):
        raise ConfigError(f"Unknown key in {place}: {', '.join(unknown)}")
    return {
        key: check_attention_value(key, value, place)
        for key, value in raw.items()
        if value is not None
    }


def channel_block(raw: Any, place: str = "attention") -> dict[str, Any] | None:
    """What a channel says: a rule, and under ``members`` that of single creatures."""
    if raw is None:
        return None
    if not isinstance(raw, Mapping):
        return rule_block(raw, place)
    rest = dict(raw)
    members, changed_at = rest.pop(MEMBERS, None), rest.pop(CHANGED_AT, None)
    block: dict[str, Any] = rule_block(rest, place)
    if apart := by_name(members, f"{place}.{MEMBERS}"):
        block[MEMBERS] = apart
    if isinstance(changed_at, (int, float)):
        block[CHANGED_AT] = changed_at
    return block


def by_name(raw: Any, place: str = "attention") -> dict[str, dict[str, Any]]:
    """A rule each for several creatures or channels, by name."""
    if raw is None:
        return {}
    if not isinstance(raw, Mapping):
        raise ConfigError(f"{place} must be a mapping, got {raw!r}")
    blocks = {
        str(name): rule_block(one, f"{place}.{name}") for name, one in raw.items()
    }
    return {name: block for name, block in blocks.items() if block}


def changed_block(
    before: Mapping[str, Any] | None, change: Any, at: float
) -> dict[str, Any]:
    """``before`` with ``change`` made to it at the time ``at``.

    A field of ``None`` goes back to what holds without it, and so does a member; of a
    member only the fields named are changed.
    """
    if isinstance(change, str):
        change = {"mode": change}
    if not isinstance(change, Mapping):
        raise ConfigError(f"attention must be a mode or a mapping, got {change!r}")
    before, change = dict(before or {}), dict(change)
    change.pop(CHANGED_AT, None)
    apart = dict(before.pop(MEMBERS, None) or {})
    told = change.pop(MEMBERS, None) or {}
    if not isinstance(told, Mapping):
        raise ConfigError(f"attention.{MEMBERS} must be a mapping, got {told!r}")
    for who, one in told.items():
        one = {"mode": one} if isinstance(one, str) else one
        known = {} if one is None else apart.get(who, {})
        apart[who] = {**known, **(one if isinstance(one, Mapping) else {})}
    return {
        **(channel_block({**before, **change, MEMBERS: apart}) or {}),
        CHANGED_AT: at,
    }


def newer_block(
    one: dict[str, Any] | None, other: dict[str, Any] | None
) -> dict[str, Any] | None:
    """What was said last of a channel, by two parts of a team."""
    said = [block for block in (one, other) if block is not None]
    return max(said, key=lambda block: block.get(CHANGED_AT) or 0, default=None)


def said_of(block: Mapping[str, Any] | None, names: Iterable[str]) -> dict[str, Any]:
    """What a channel says of the one member that ``names`` mean."""
    apart = (block or {}).get(MEMBERS) or {}
    return next((apart[name] for name in names if name in apart), {})


def members_called(
    block: dict[str, Any] | None, now: Mapping[str, str]
) -> dict[str, Any] | None:
    """A channel's block with the members in ``now`` under the names it gives them."""
    if not block or MEMBERS not in block:
        return block
    apart = {now.get(who, who): one for who, one in block[MEMBERS].items()}
    return {**block, MEMBERS: apart}


def without_time(block: Mapping[str, Any] | None) -> dict[str, Any]:
    """A channel's block as a person writes it."""
    return {key: value for key, value in (block or {}).items() if key != CHANGED_AT}


__all__ = [
    "ADDRESSED",
    "AttentionRule",
    "EVERYONE",
    "MODES",
    "NAMED",
    "RULE_KEYS",
    "by_name",
    "changed_block",
    "channel_block",
    "check_attention_value",
    "members_called",
    "newer_block",
    "rule_block",
    "said_of",
    "without_time",
]
