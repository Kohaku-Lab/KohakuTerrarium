"""Events without their long texts, for who only needs their order and what they are about.

A long session is far larger than what is asked of most of its events. A text that was
left out raises when somebody reads it, so an answer that depends on it is never wrong.
"""

from hashlib import sha256
from typing import Any, NoReturn

from kohakuterrarium.session.store.events.digest import COMPACT_TYPES

# Texts from this length on are left out.
LONG = 1000
_MARK = "kt-left-out:"
# Read word for word wherever they stand.
_WHOLE_TYPES = frozenset(
    {*COMPACT_TYPES, "inbound_message", "user_input_injected", "job_told"}
)


class WholeLogNeededError(Exception):
    """The answer depends on a text that was left out."""


class _LeftOut(str):
    """Stands for a long text; nobody can read it, only compare it with another one."""

    __slots__ = ()

    @classmethod
    def of(cls, text: str) -> "_LeftOut":
        return cls(_MARK + sha256(text.encode("utf-8", "surrogatepass")).hexdigest())

    __hash__ = str.__hash__

    def __bool__(self) -> bool:
        return True

    def __eq__(self, other: object) -> bool:
        if isinstance(other, str) and not isinstance(other, _LeftOut):
            if len(other) < LONG:
                return False
            raise WholeLogNeededError
        return str.__eq__(self, other)

    def __ne__(self, other: object) -> bool:
        return not self == other

    def _unreadable(self, *_: Any, **__: Any) -> NoReturn:
        raise WholeLogNeededError

    __contains__ = __getitem__ = __iter__ = __len__ = _unreadable
    count = find = index = startswith = endswith = strip = split = _unreadable


def _light(value: Any) -> Any:
    """``value`` without its long texts; the same object when it has none."""
    if isinstance(value, str):
        return value if len(value) < LONG else _LeftOut.of(value)
    if isinstance(value, dict):
        kept = {key: _light(one) for key, one in value.items()}
        return kept if any(kept[key] is not value[key] for key in value) else value
    if isinstance(value, list):
        items = [_light(one) for one in value]
        return items if any(a is not b for a, b in zip(items, value)) else value
    return value


def light_event(event: dict[str, Any]) -> dict[str, Any]:
    """``event`` without its long texts; the same object when it has none."""
    if event.get("type") in _WHOLE_TYPES:
        return event
    path = event.pop("parent_branch_path", None)
    light = _light(event)
    if path is not None:
        event["parent_branch_path"] = light["parent_branch_path"] = path
    return light


def refuse_left_out(value: Any) -> None:
    """Raise :class:`WholeLogNeededError` when a text in ``value`` was left out."""
    if isinstance(value, str):
        if str.find(value, _MARK) >= 0:
            raise WholeLogNeededError
    elif isinstance(value, dict):
        for one in value.values():
            refuse_left_out(one)
    elif isinstance(value, (list, tuple)):
        for one in value:
            refuse_left_out(one)


__all__ = ["WholeLogNeededError", "light_event", "refuse_left_out"]
