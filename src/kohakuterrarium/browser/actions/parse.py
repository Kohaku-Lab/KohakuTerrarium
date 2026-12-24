"""Reading the ``actions`` argument: what a model wrote, checked before any is done.

``parse_actions`` accepts a list of mappings, a JSON string, or a call body
containing JSON, and returns typed :class:`Action` values or raises
``ActionSpecError`` naming the action and field.
"""

import json
import math
import re
from collections.abc import Mapping, Sequence
from typing import Any

from kohakuterrarium.browser.actions.kinds import (
    ACTION_NEUTRALS,
    ALL_FIELDS,
    BUTTONS,
    CALLED,
    CONDITIONS,
    FIELDS,
    KINDS,
    FORM,
    LONG_LIST_S,
    MAX_TEXT_CHARS,
    MODIFIERS,
    REF_PATTERN,
    REPEAT_TIMES,
    SCROLL_DEFAULT_PX,
    SCROLL_MAX_PX,
    Action,
    Condition,
    Control,
)
from kohakuterrarium.browser.errors import ActionSpecError
from kohakuterrarium.utils.steps.conditions import ConditionError, one_condition
from kohakuterrarium.utils.steps.words import (
    BROWSER,
    KIND_WORDS,
    WordsError,
    browser_keys,
    own_list,
    own_words,
)

_PAIRS = (("x", "y"), ("to_x", "to_y"), ("dx", "dy"))
_OWN_KIND = {"checked": "check", "accept": "dialog"}
_WAITS_FOR = ("until", "text", "text_gone")
_FENCE = re.compile(r"```[A-Za-z]*\s*(.*?)```", re.DOTALL)


def is_neutral(value: Any, neutral: Any) -> bool:
    """Whether ``value`` is the "not given" value ``neutral``, also as text-format text."""
    if value is None:
        return True
    if isinstance(neutral, bool):
        if isinstance(value, str):
            return value.strip().lower() == str(neutral).lower()
        return value is neutral
    if isinstance(neutral, (int, float)):
        if isinstance(value, str):
            try:
                return float(value) == neutral
            except ValueError:
                return False
        return not isinstance(value, bool) and value == neutral
    if isinstance(neutral, list):
        return value in ([], (), "", "[]")
    if isinstance(neutral, dict):
        if isinstance(value, Mapping):
            return all(_empty(part) for part in value.values())
        return value in ("", "{}")
    return value == neutral


def _empty(value: Any) -> bool:
    if isinstance(value, Mapping):
        return all(_empty(part) for part in value.values())
    return value in (None, "", False, 0) or value in ([], ())


def _given(item: dict[str, Any], key: str) -> bool:
    return key in item and not is_neutral(item[key], ACTION_NEUTRALS[key])


def _settle(where: str, kind: str, item: dict[str, Any]) -> None:
    """Apply precedence, then drop neutral values, so a filled-in call means the minimal one.

    A given ``ref`` / ``to`` wins over its coordinates and ``ref`` over ``role``
    and ``name``, which win over coordinates too; ``secret`` wins over ``text``,
    and a target over scroll offsets. The ``seconds`` of a ``wait`` for something
    are the longest it may take. A coordinate pair is dropped only when both are
    0. A real value on another kind's field is an error.
    """
    if _given(item, "ref"):
        for key in CALLED:
            item.pop(key, None)
    aimed = any(_given(item, key) for key in ("ref", "role", "name"))
    for given, x, y in ((aimed, "x", "y"), (_given(item, "to"), "to_x", "to_y")):
        if given:
            item.pop(x, None)
            item.pop(y, None)
    if kind == "scroll" and aimed:
        item.pop("dx", None)
        item.pop("dy", None)
    if kind == "type" and _given(item, "secret"):
        item.pop("text", None)
    if kind == "wait" and any(_given(item, key) for key in _WAITS_FOR):
        seconds = item.pop("seconds", None)
        if not _given(item, "timeout") and seconds is not None:
            item["timeout"] = seconds
    for a, b in _PAIRS:
        if not _given(item, a) and not _given(item, b):
            item.pop(a, None)
            item.pop(b, None)
    for key in [k for k in item if k in ACTION_NEUTRALS]:
        own = _OWN_KIND.get(key)
        if own is not None and own != kind:
            del item[key]
        elif key == "text" and kind == "type":
            continue
        elif not any(key in pair for pair in _PAIRS) and not _given(item, key):
            del item[key]
    for key in sorted(str(k) for k in item):
        if key in ALL_FIELDS and key not in FIELDS[kind]:
            neutral = json.dumps(ACTION_NEUTRALS[key])
            raise _fail(
                where,
                kind,
                f"field {key!r} does not apply to {kind}; set it to {neutral} or "
                "remove it",
            )


def _fail(where: str, kind: str | None, message: str) -> ActionSpecError:
    return ActionSpecError(f"{where}{f' ({kind})' if kind else ''}: {message}")


def _load_text(text: str) -> Any:
    body = text.strip()
    fenced = _FENCE.search(body)
    if fenced:
        body = fenced.group(1).strip()
    try:
        return json.loads(body)
    except ValueError:
        pass
    starts = [i for i in (body.find("["), body.find("{")) if i >= 0]
    if not starts:
        raise ActionSpecError(
            "actions must be a JSON list of action objects, e.g. "
            '[{"kind": "click", "ref": "e5"}]'
        )
    try:
        value, _ = json.JSONDecoder().raw_decode(body, min(starts))
    except ValueError as exc:
        raise ActionSpecError(f"actions is not valid JSON: {exc}") from None
    return value


def _items(value: Any) -> list[Any]:
    if isinstance(value, str):
        value = _load_text(value)
    if isinstance(value, Mapping):
        inner = own_list(value, BROWSER)
        if "actions" in inner and not any(
            word in value for word in KIND_WORDS[BROWSER]
        ):
            return _items(inner["actions"])
        value = [value]
    if not isinstance(value, (list, tuple)):
        raise ActionSpecError("actions must be a list of action objects")
    if not value:
        raise ActionSpecError("actions is empty; give at least one action")
    return list(value)


def parse_actions(
    value: Any, *, files: Sequence[str] = (), secrets: Sequence[str] | None = None
) -> list[Action]:
    """Validate the ``actions`` argument into typed actions.

    ``files`` is the batch-level file list ``upload`` indexes into;
    ``secrets``, when given, lists the secret names ``type`` may use.
    """
    return _parse_list(_items(value), "actions", len(files), secrets)


def all_kinds(actions: Sequence[Action]) -> set[str]:
    """Every kind in ``actions``, those inside a ``repeat`` included."""
    return {action.kind for action in actions}.union(
        *(all_kinds(action.steps) for action in actions)
    )


def _parse_list(
    items: Sequence[Any],
    path: str,
    file_count: int,
    secrets: Sequence[str] | None,
) -> list[Action]:
    actions = []
    for index, item in enumerate(items):
        where = f"{path}[{index}]"
        if not isinstance(item, Mapping):
            raise _fail(where, None, "each action must be an object with a 'kind'")
        actions.append(_parse_one(index, where, dict(item), file_count, secrets))
    return actions


def _parse_one(
    index: int,
    where: str,
    item: dict[str, Any],
    file_count: int,
    secrets: Sequence[str] | None,
) -> Action:
    try:
        item = own_words(item, BROWSER)
    except WordsError as exc:
        raise _fail(where, None, str(exc)) from None
    kind = item.pop("kind", None)
    if not isinstance(kind, str) or not kind:
        raise _fail(where, None, f"missing 'kind'; one of {', '.join(KINDS)}")
    if kind not in FIELDS:
        raise _fail(where, None, f"unknown kind {kind!r}; one of {', '.join(KINDS)}")
    unknown = sorted(str(k) for k in item if k not in ALL_FIELDS)
    if unknown:
        allowed = ", ".join(sorted(FIELDS[kind])) or "none"
        raise _fail(where, kind, f"unknown field {unknown[0]!r}; allowed: {allowed}")
    _settle(where, kind, item)
    reader = _Reader(where, kind, item)
    values: dict[str, Any] = {"index": index, "kind": kind}
    match kind:
        case "open":
            values["url"] = reader.text("url", required=True)
        case "click":
            values.update(_click(reader))
        case "type":
            values.update(_type(reader, secrets))
        case "select":
            values.update(reader.target())
            values["values"] = reader.strings("values")
        case "check":
            values.update(reader.target())
            values["checked"] = reader.boolean("checked", True)
        case "press":
            values["key"] = browser_keys(reader.text("key", required=True, limit=64))
            values.update(reader.target(required=False))
        case "hover":
            values.update(reader.point_or_target())
        case "scroll":
            values.update(_scroll(reader))
        case "drag":
            values.update(reader.point_or_ref("ref", "x", "y"))
            values.update(reader.point_or_ref("to", "to_x", "to_y"))
        case "upload":
            values.update(reader.point_or_target())
            values["files"] = reader.indexes("files", file_count)
        case "wait":
            values.update(_wait(reader))
        case "repeat":
            values.update(_repeat(reader, file_count, secrets))
        case "dialog":
            values["accept"] = reader.boolean("accept", True)
            values["text"] = reader.text("text", required=False)
    return Action(**values)


def _click(reader: "_Reader") -> dict[str, Any]:
    values: dict[str, Any] = {
        "button": reader.choice("button", BUTTONS, "left"),
        "double": reader.boolean("double", False),
        "modifiers": reader.modifiers(),
    }
    values.update(reader.point_or_target())
    return values


def _type(reader: "_Reader", secrets: Sequence[str] | None) -> dict[str, Any]:
    values: dict[str, Any] = {
        **reader.target(required="secret" in reader.item),
        "submit": reader.boolean("submit", False),
        "slowly": reader.boolean("slowly", False),
    }
    if "secret" in reader.item:
        if values["slowly"]:
            raise reader.fail(
                "a secret cannot be typed slowly: it is set in one step on the "
                "checked element; set slowly to false or remove it"
            )
        name = reader.text("secret", required=True, limit=128)
        if secrets is not None and name not in secrets:
            known = ", ".join(secrets) or "none are configured"
            raise reader.fail(f"unknown secret {name!r}; known secrets: {known}")
        values["secret"] = name
    else:
        values["text"] = reader.text("text", required=False, empty=True) or ""
        if not values["text"] and "ref" not in values and "control" not in values:
            raise reader.fail("it needs text, and a target when a field is to be empty")
    return values


def _scroll(reader: "_Reader") -> dict[str, Any]:
    if target := reader.target(required=False):
        return target
    default = 0.0 if "dx" in reader.item else SCROLL_DEFAULT_PX
    dy = reader.number("dy", -SCROLL_MAX_PX, SCROLL_MAX_PX, default)
    dx = reader.number("dx", -SCROLL_MAX_PX, SCROLL_MAX_PX, 0.0)
    at = reader.point_or_target() if "x" in reader.item or "y" in reader.item else {}
    return {**at, "dx": dx, "dy": dy}


def _wait(reader: "_Reader") -> dict[str, Any]:
    if "seconds" in reader.item:
        return {"seconds": reader.number("seconds", 0, LONG_LIST_S)}
    given = [key for key in _WAITS_FOR if key in reader.item]
    if len(given) > 1:
        raise reader.fail(f"it waits for {' and '.join(given)}; {FORM}")
    if given == ["until"]:
        until = reader.condition("until")
    elif given:
        gone = given == ["text_gone"]
        until = Condition(text=reader.text(given[0], required=True), gone=gone)
    else:
        raise reader.fail(
            "wait needs 'until', 'text', 'text_gone' or 'seconds' above 0; set one of them"
        )
    values: dict[str, Any] = {"until": until}
    if "timeout" in reader.item:
        values["timeout"] = reader.number("timeout", 0, LONG_LIST_S)
    return values


def _repeat(
    reader: "_Reader", file_count: int, secrets: Sequence[str] | None
) -> dict[str, Any]:
    steps = reader.item.get("steps")
    if isinstance(steps, str):
        steps = _load_text(steps)
    if not isinstance(steps, (list, tuple)) or not steps:
        raise reader.fail("field 'steps' must be a list of actions")
    if "times" not in reader.item and "until" not in reader.item:
        raise reader.fail("repeat needs 'times' or 'until'")
    times = reader.whole("times", reader.item.get("times")) or REPEAT_TIMES
    return {
        "steps": tuple(
            _parse_list(steps, f"{reader.where}.steps", file_count, secrets)
        ),
        "times": times,
        "until": reader.condition("until") if "until" in reader.item else None,
    }


class _Reader:
    """Typed field access for one action, raising ``ActionSpecError`` that names the field."""

    def __init__(self, where: str, kind: str, item: dict[str, Any]) -> None:
        self.where, self.kind, self.item = where, kind, item

    def fail(self, message: str) -> ActionSpecError:
        return _fail(self.where, self.kind, message)

    def ref(self, key: str, *, required: bool = True, hint: str = "") -> str | None:
        value = self.item.get(key)
        if value is None:
            if required:
                extra = f" ({hint})" if hint else ""
                raise self.fail(f"field {key!r} is required{extra}")
            return None
        if not isinstance(value, str) or not REF_PATTERN.fullmatch(value.strip()):
            raise self.fail(
                f"field {key!r} must be a ref from a snapshot, like 'e12', got {value!r}"
            )
        return value.strip()

    def target(self, *, required: bool = True, hint: str = "") -> dict[str, Any]:
        """``ref``, or the ``control`` that ``role`` and ``name`` call."""
        if "ref" not in self.item and any(key in self.item for key in CALLED):
            called = {key: self.item[key] for key in CALLED if key in self.item}
            return {"control": self.control(called, "")}
        also = "or 'role' and 'name'" + (f", {hint}" if hint else "")
        ref = self.ref("ref", required=required, hint=also)
        return {"ref": ref} if ref is not None else {}

    def point_or_target(self) -> dict[str, Any]:
        """The target when given, else ``x`` and ``y`` in CSS pixels."""
        if "x" in self.item or "y" in self.item:
            return self.point_or_ref("ref", "x", "y")
        return self.target(hint="or 'x' and 'y' in CSS pixels")

    def control(self, value: Any, at: str) -> Control:
        """The control ``value`` calls; ``at`` leads the field names in a fault."""
        if isinstance(value, str):
            value = {"name": value}
        if not isinstance(value, Mapping):
            raise self.fail(f"{at or 'the control'} must have a role and a name")
        unknown = sorted(str(key) for key in value if key not in CALLED)
        if unknown:
            raise self.fail(f"{at} has no {unknown[0]!r}; it takes {', '.join(CALLED)}")
        said = [value.get(key) or "" for key in ("role", "name", "row")]
        if not all(isinstance(part, str) for part in said):
            raise self.fail("fields 'role', 'name' and 'row' must be strings")
        role, name, row = (" ".join(part.split()) for part in said)
        row = row.rstrip("…").rstrip()
        if not role and not name:
            alone = "row" if row else "nth"
            raise self.fail(f"{alone!r} goes with 'role' and 'name'")
        if len(name) > MAX_TEXT_CHARS:
            raise self.fail(f"field 'name' is longer than {MAX_TEXT_CHARS} characters")
        return Control(role.lower(), name, self.whole("nth", value.get("nth")), row)

    def whole(self, key: str, value: Any) -> int | None:
        """A count from 1; ``None`` when not given."""
        if value in (None, "", 0, "0"):
            return None
        try:
            number = float(value)
        except (TypeError, ValueError):
            number = math.nan
        if number < 1 or number != int(number if math.isfinite(number) else 0):
            raise self.fail(f"field {key!r} must be a whole number from 1")
        return int(number)

    def condition(self, key: str) -> Condition:
        """One condition: ``{"text": "Saved"}``, ``{"control_gone": {"name": "Next"}}``."""
        try:
            read = one_condition(self.item[key], kinds=CONDITIONS)
        except ConditionError as exc:
            raise self.fail(f"field {key!r}: {exc}; {FORM}") from None
        ((name, part),) = read.items()
        gone = name.endswith("_gone")
        if name.startswith("control"):
            return Condition(control=self.control(part, f"{key}.{name}"), gone=gone)
        if not isinstance(part, str):
            raise self.fail(f"{key}.{name} must be a string; {FORM}")
        return Condition(text=part, gone=gone)

    def point_or_ref(self, ref: str, x: str, y: str) -> dict[str, Any]:
        """The ``ref`` field when given, else the ``x`` / ``y`` pair in CSS pixels."""
        if ref in self.item:
            return {ref: self.ref(ref)}
        if x in self.item or y in self.item:
            return {x: self.number(x, 0, 100000), y: self.number(y, 0, 100000)}
        return {ref: self.ref(ref, hint=f"or '{x}' and '{y}' in CSS pixels")}

    def text(
        self,
        key: str,
        *,
        required: bool,
        empty: bool = False,
        limit: int = MAX_TEXT_CHARS,
    ) -> str | None:
        value = self.item.get(key)
        if value is None:
            if required:
                raise self.fail(f"field {key!r} is required")
            return None
        if not isinstance(value, str):
            raise self.fail(f"field {key!r} must be a string")
        if not value and not empty:
            raise self.fail(f"field {key!r} must not be empty")
        if len(value) > limit:
            raise self.fail(f"field {key!r} is longer than {limit} characters")
        return value

    def boolean(self, key: str, default: bool) -> bool:
        value = self.item.get(key, default)
        if isinstance(value, str) and value.lower() in ("true", "false"):
            return value.lower() == "true"
        if not isinstance(value, bool):
            raise self.fail(f"field {key!r} must be true or false")
        return value

    def number(
        self, key: str, low: float, high: float, default: float | None = None
    ) -> float:
        value = self.item.get(key, default)
        if value is None:
            raise self.fail(f"field {key!r} is required")
        if isinstance(value, str):
            try:
                value = float(value)
            except ValueError:
                raise self.fail(f"field {key!r} must be a number") from None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise self.fail(f"field {key!r} must be a number")
        if not math.isfinite(value) or not low <= value <= high:
            raise self.fail(f"field {key!r} must be between {low:g} and {high:g}")
        return float(value)

    def choice(self, key: str, options: Sequence[str], default: str) -> str:
        value = self.item.get(key, default)
        if value not in options:
            raise self.fail(f"field {key!r} must be one of {', '.join(options)}")
        return value

    def modifiers(self) -> tuple[str, ...]:
        value = self.item.get("modifiers", [])
        if isinstance(value, str):
            value = [value]
        if not isinstance(value, (list, tuple)) or any(
            m not in MODIFIERS for m in value
        ):
            raise self.fail(
                f"field 'modifiers' must list keys from {', '.join(MODIFIERS)}"
            )
        return tuple(value)

    def strings(self, key: str) -> tuple[str, ...]:
        value = self.item.get(key)
        if isinstance(value, str):
            value = [value]
        if (
            not isinstance(value, (list, tuple))
            or not value
            or not all(isinstance(v, str) for v in value)
        ):
            raise self.fail(f"field {key!r} must be a non-empty list of option labels")
        return tuple(value)

    def indexes(self, key: str, file_count: int) -> tuple[int, ...]:
        value = self.item.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            value = [value]
        if not isinstance(value, (list, tuple)) or not value:
            raise self.fail(
                f"field {key!r} must list indexes into the call's 'files' argument"
            )
        for number in value:
            if isinstance(number, bool) or not isinstance(number, int):
                raise self.fail(f"field {key!r} must contain integer indexes")
            if not 0 <= number < file_count:
                raise self.fail(
                    f"file index {number} is out of range: the call's 'files' "
                    f"argument has {file_count} entr{'y' if file_count == 1 else 'ies'}"
                )
        return tuple(value)
