"""Reading a condition as it is meant, whichever way a model wrote it."""

import json
from collections.abc import Mapping, Sequence
from typing import Any

# The words that say which condition it is, beside ``{"text": "Done"}``.
_SAID = "that"
# Where the text of such a condition may stand.
_VALUES = ("text", "value", "title", "path")
_CONTROL = ("role", "name", "row", "nth")
_EMPTY = (None, "", [], {})


class ConditionError(ValueError):
    """What was written is no condition, or could be read as two; the text says so."""


def one_condition(
    given: Any,
    *,
    kinds: Sequence[str],
    flags: Sequence[str] = (),
    extra: Sequence[str] = (),
) -> dict[str, Any]:
    """``given`` as ``{kind: value}`` with the ``extra`` fields it has.

    ``flags`` are the kinds whose value may be left out. Read alike are
    ``{"text": "A"}``, ``{"that": "text", "text": "A"}``, ``{"that": {"text": "A"}}``
    and ``{"text": {"value": "A"}}``.
    """
    fields = _fields(given, flags)
    said = fields.pop(_SAID, None)
    if isinstance(said, Mapping):
        if set(fields) - set(extra):
            raise ConditionError("it holds two conditions")
        fields = {**fields, **_fields(said, flags)}
        said = fields.pop(_SAID, None)
    others = set(fields) & (set(kinds) - {"changed"})
    if fields.get("changed") is False and (said or others) and said != "changed":
        # filled in beside the condition that is meant
        del fields["changed"]
    if said is not None:
        return _said(said, fields, kinds, flags, extra)
    if set(fields) - set(extra) <= set(_CONTROL) and "control" in kinds:
        fields = _as_control(fields, "control")
    named = [kind for kind in kinds if kind in fields]
    if len(named) != 1:
        raise ConditionError("it holds two conditions" if named else "it holds none")
    return _single(named[0], fields, flags, extra)


def _fields(given: Any, flags: Sequence[str]) -> dict[str, Any]:
    if isinstance(given, str) and given.lstrip().startswith("{"):
        try:
            given = json.loads(given)
        except ValueError:
            raise ConditionError("it is not valid JSON") from None
    if isinstance(given, str) and given.strip():
        return {given.strip(): True} if given.strip() in flags else {"text": given}
    if not isinstance(given, Mapping):
        raise ConditionError("it holds none")
    return {str(k): v for k, v in given.items() if not _is_empty(k, v)}


def _is_empty(name: str, value: Any) -> bool:
    if isinstance(value, Mapping):
        return all(_is_empty("", part) for part in value.values())
    if value is False or value == 0:
        # ``changed: false`` is a condition of its own; other zeros are filled in
        return name != "changed"
    return value in _EMPTY


def _said(
    kind: Any,
    fields: dict[str, Any],
    kinds: Sequence[str],
    flags: Sequence[str],
    extra: Sequence[str],
) -> dict[str, Any]:
    """``{"that": "text_gone", "text": "A"}``: ``kind`` with its value beside it."""
    if kind not in kinds:
        raise ConditionError(f"there is no {kind!r}")
    if kind.startswith("control") and kind not in fields:
        return _single(kind, _as_control(fields, kind), flags, extra)
    values = [name for name in (kind, *_VALUES) if name in fields]
    values = list(dict.fromkeys(values))
    others = [name for name in fields if name in kinds and name not in values]
    if others or len(values) > 1:
        both = " and ".join([kind, *(others or values[1:])])
        raise ConditionError(f"it could mean {both}")
    if values:
        fields[kind] = fields.pop(values[0])
    elif kind in flags:
        fields[kind] = True
    else:
        raise ConditionError(f"{kind} needs what it is about")
    return _single(kind, fields, flags, extra)


def _as_control(fields: dict[str, Any], kind: str) -> dict[str, Any]:
    called = {name: fields.pop(name) for name in _CONTROL if name in fields}
    return {**fields, kind: called} if called else fields


def _single(
    kind: str, fields: dict[str, Any], flags: Sequence[str], extra: Sequence[str]
) -> dict[str, Any]:
    """``kind`` with its value and extras; every other field is named."""
    if kind not in fields:
        raise ConditionError(f"{kind} needs what it is about")
    value = fields.pop(kind)
    if isinstance(value, Mapping) and not kind.startswith("control"):
        inner = dict(value)
        hoisted = {name: inner.pop(name) for name in extra if name in inner}
        if set(hoisted) & set(fields):
            raise ConditionError(f"{sorted(hoisted)[0]} is given twice")
        fields.update(hoisted)
        values = [name for name in (kind, *_VALUES, "ms") if name in inner]
        if len(inner) > 1 or len(values) != len(inner):
            raise ConditionError(f"{kind} holds more than its value")
        if not inner and kind not in flags:
            raise ConditionError(f"{kind} needs what it is about")
        value = inner[values[0]] if inner else True
    unknown = [name for name in fields if name not in extra]
    if unknown:
        raise ConditionError(f"it has no {unknown[0]!r}")
    return {kind: value, **fields}
