"""Read a list of steps as a model wrote it, and find every fault before any is done."""

import json
import math
from typing import Any

from kohakuterrarium.computer.errors import StepListError
from kohakuterrarium.computer.steps.kinds import (
    BUTTONS,
    CONDITION,
    CONDITIONS,
    FIELDS,
    FORM,
    KINDS,
    LANGUAGES,
    NUMBER,
    POINT_LIST,
    READ,
    REGION,
    STEPS,
    WHOLE,
)
from kohakuterrarium.utils.steps.conditions import ConditionError, one_condition
from kohakuterrarium.utils.steps.words import COMPUTER, WordsError, own_words

# Models fill unused fields with these.
EMPTY = (None, "", [], {})
MAX_FAULTS = 6
DEFAULT_STILL_MS = 400.0
MIN_REGION = 8
# Fields that say how long or how often.
AMOUNTS = frozenset({"ms", "count", "times", "timeout", "nth", "seconds"})
# Fields that count from 1, where 0 means not given.
FROM_ONE = frozenset({"count", "times", "nth"})


def checked_steps(
    raw: Any, size: tuple[int, int], kinds: frozenset[str] | None = None
) -> list[dict[str, Any]]:
    """The steps with clean values; raises ``StepListError`` naming every fault.

    ``kinds`` are the kinds the place can do, all when not given.
    """
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raise StepListError(["steps is not a list of steps in JSON"]) from None
    if isinstance(raw, dict):
        raw = [raw]
    if not isinstance(raw, list) or not raw:
        raise StepListError(
            ['steps must be a list such as [{"do": "click", "x": 400, "y": 300}]']
        )
    reader = _Reader(size, frozenset(KINDS) if kinds is None else kinds)
    steps = reader.steps(raw, "")
    if reader.faults:
        more = len(reader.faults) - MAX_FAULTS
        shown = reader.faults[:MAX_FAULTS]
        shown += [f"and {more} more"] if more > 0 else []
        raise StepListError(shown + ([reader.form] if reader.form else []))
    return steps


def checked_region(raw: Any, size: tuple[int, int]) -> tuple[int, int, int, int] | None:
    """A region that lies on the screen, ``None`` for the whole of it."""
    if raw in EMPTY:
        return None
    reader = _Reader(size, frozenset())
    region = reader.region(raw, "region")
    if reader.faults:
        raise StepListError(reader.faults)
    return region


class _Reader:
    """Collects the faults of one list while it reads it."""

    def __init__(self, size: tuple[int, int], kinds: frozenset[str]) -> None:
        self.faults: list[str] = []
        # how a condition is written, when one was not
        self.form = ""
        self._size = size
        self._kinds = kinds

    def steps(self, raw: list[Any], path: str) -> list[dict[str, Any]]:
        read = []
        for index, step in enumerate(raw):
            where = f"step {path}{index + 1}"
            if not isinstance(step, dict):
                self.faults.append(f"{where} is not an object")
                continue
            read.append(self._step(step, where, f"{path}{index + 1}."))
        return read

    def region(self, raw: Any, where: str) -> tuple[int, int, int, int] | None:
        try:
            x, y, width, height = (int(float(value)) for value in raw)
        except (TypeError, ValueError):
            self.faults.append(f"{where} must be [x, y, width, height]")
            return None
        full_w, full_h = self._size
        if not (0 <= x < full_w and 0 <= y < full_h and width > 0 and height > 0):
            self.faults.append(f"{where} lies outside the screen ({full_w}x{full_h})")
            return None
        x, y = min(x, full_w - MIN_REGION), min(y, full_h - MIN_REGION)
        return (
            x,
            y,
            max(MIN_REGION, min(width, full_w - x)),
            max(MIN_REGION, min(height, full_h - y)),
        )

    def _step(self, raw: dict[str, Any], where: str, path: str) -> dict[str, Any]:
        try:
            raw = own_words(raw, COMPUTER)
        except WordsError as exc:
            self.faults.append(f"{where}: {exc}")
            return {}
        name = raw.get("do")
        if name not in KINDS or name not in self._kinds:
            known = ", ".join(kind for kind in KINDS if kind in self._kinds)
            self.faults.append(f"{where}: there is no {name!r}; there are {known}")
            return {}
        kind = KINDS[name]
        step: dict[str, Any] = {"do": name}
        on_text = name == "click" and raw.get("text") not in EMPTY
        for field, value in raw.items():
            if field == "do" or value in EMPTY:
                continue
            if field in FROM_ONE and value in (0, "0"):
                continue
            # the place of a text is read, so a point beside it says nothing
            if on_text and field in ("x", "y"):
                continue
            if field not in kind.fields:
                takes = ", ".join(kind.needs + kind.may)
                self.faults.append(f"{where}: {name} has no {field}; it takes {takes}")
                continue
            step[field] = self._value(field, value, f"{where}: {field}", path)
        self.faults += [
            f"{where}: {name} needs {field}"
            for field in kind.needs
            if field not in step
        ]
        self._fits(step, where)
        return step

    def _value(self, field: str, value: Any, where: str, path: str) -> Any:
        match FIELDS[field]:
            case kind if kind in (NUMBER, WHOLE):
                number = self._number(value, where, kind == WHOLE)
                if field in AMOUNTS and number < 0:
                    self.faults.append(f"{where} must not be negative")
                return number
            case kind if kind == POINT_LIST:
                return self._points(value, where)
            case kind if kind == REGION:
                return self.region(value, where)
            case kind if kind == CONDITION:
                return self._condition(value, where)
            case kind if kind == STEPS:
                if isinstance(value, list):
                    return self.steps(value, path)
                self.faults.append(f"{where} must be a list of steps")
                return []
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return str(value)
        if not isinstance(value, str):
            self.faults.append(f"{where} must be text")
            return ""
        return value

    def _number(self, value: Any, where: str, whole: bool) -> float | int:
        try:
            number = float(value)
        except (TypeError, ValueError):
            number = math.nan
        if not math.isfinite(number):
            self.faults.append(f"{where} must be a number")
            return 0
        return int(number) if whole else number

    def _points(self, value: Any, where: str) -> list[tuple[float, float]]:
        try:
            points = [
                (
                    (float(point["x"]), float(point["y"]))
                    if isinstance(point, dict)
                    else (float(point[0]), float(point[1]))
                )
                for point in value
            ]
        except (TypeError, ValueError, KeyError, IndexError):
            self.faults.append(f"{where} must be a list of points [x, y]")
            return []
        for x, y in points:
            self._on_screen(x, y, where)
        return points

    def _condition(self, value: Any, where: str) -> dict[str, Any]:
        inside = ""
        if isinstance(value, dict) and isinstance(value.get("file"), str):
            # what a file must have in it, not what stands on the screen
            value = dict(value)
            inside = value.pop("text", "")
        try:
            given = one_condition(
                value, kinds=CONDITIONS, flags=("changed", "still"), extra=("region",)
            )
        except ConditionError as exc:
            self.faults.append(f"{where}: {exc}")
            self.form = FORM
            return {}
        name = next(kind for kind in CONDITIONS if kind in given)
        read: dict[str, Any] = {}
        if name == "still" and given[name] is True:
            read[name] = DEFAULT_STILL_MS
        elif name == "still":
            read[name] = self._number(given[name], f"{where}.still", False)
        elif name == "changed":
            read[name] = bool(given[name])
        elif isinstance(given[name], str):
            read[name] = given[name]
        else:
            self.faults.append(f"{where}: {name} must be text")
            self.form = FORM
        if inside and name == "file":
            read["inside"] = str(inside)
        if given.get("region") not in EMPTY:
            read["region"] = self.region(given["region"], f"{where}.region")
        return read

    def _fits(self, step: dict[str, Any], where: str) -> None:
        """Faults that lie between the fields of one step."""
        name = step["do"]
        if ("x" in step) != ("y" in step):
            self.faults.append(f"{where}: x and y belong together")
        elif "x" in step:
            self._on_screen(step["x"], step["y"], where)
        if name == "click" and "text" not in step:
            alone = [field for field in READ if step.pop(field, None)]
            if alone:
                self.faults.append(f"{where}: {alone[0]} goes with text")
        if name == "move" and ("path" in step) == ("x" in step):
            self.faults.append(f"{where}: move needs either x and y, or path")
        if name == "drag" and 0 < len(step.get("path", [])) < 2:
            self.faults.append(f"{where}: drag needs a path of two points or more")
        if step.get("button", "left") not in BUTTONS:
            self.faults.append(f"{where}: button must be one of {', '.join(BUTTONS)}")
        if step.get("language", "bash") not in LANGUAGES:
            self.faults.append(f"{where}: language must be bash or python")
        if name == "wait" and "until" not in step and "ms" not in step:
            self.faults.append(f"{where}: wait needs ms or until")
        if name == "listen" and step.get("seconds") == 0:
            self.faults.append(f"{where}: listen needs more than 0 seconds")
        if name == "scroll" and not step.get("dx") and not step.get("dy"):
            self.faults.append(f"{where}: scroll needs dy or dx, in notches")
        if name == "repeat" and "times" not in step and "until" not in step:
            self.faults.append(f"{where}: repeat needs times or until")

    def _on_screen(self, x: float, y: float, where: str) -> None:
        width, height = self._size
        if not (0 <= x < width and 0 <= y < height):
            fault = (
                f"{where}: ({x:g}, {y:g}) lies outside the screen ({width}x{height})"
            )
            self.faults.append(fault)
