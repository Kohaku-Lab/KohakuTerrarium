"""``computer_do``: a list of operations on the screen in one call."""

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from kohakuterrarium.builtins.tools.arguments import ArgumentError, text_arg
from kohakuterrarium.builtins.tools.computer.common import PLACE_ARG, ComputerTool
from kohakuterrarium.builtins.tools.computer.pictures import Reader
from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.computer.access import computer_access
from kohakuterrarium.computer.steps.kinds import (
    BUTTONS,
    CONDITION,
    CONDITIONS,
    FIELDS,
    GO,
    KINDS,
    LANGUAGES,
    NUMBER,
    POINT_LIST,
    REGION,
    STEPS,
    STOP,
    WHOLE,
)
from kohakuterrarium.computer.steps.reach import reach_of
from kohakuterrarium.modules.tool.base import ToolConfig, ToolContext, ToolResult
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.steps.words import COMPUTER, own_list

if TYPE_CHECKING:
    from kohakuterrarium.computer.session import ComputerSession
    from kohakuterrarium.computer.steps.beside import Tell
    from kohakuterrarium.computer.steps.run import StepReport

_TYPES: dict[str, dict[str, Any]] = {
    NUMBER: {"type": "number"},
    WHOLE: {"type": "integer"},
    POINT_LIST: {
        "type": "array",
        "items": {"type": "array", "items": {"type": "number"}},
    },
    REGION: {"type": "array", "items": {"type": "integer"}},
    STEPS: {"type": "array", "items": {"type": "object"}},
}
_CONDITION = {
    "type": "object",
    "description": 'Goes on once it holds: {"text_gone": "Loading"}, {"changed": true}, '
    '{"still": 500} for ms; region beside it where other parts always move; or '
    + ", ".join(k for k in CONDITIONS if k not in ("text_gone", "changed", "still")),
}
_NOTES = {
    "with": "Keys held meanwhile, e.g. ctrl+shift",
    "timeout": "Seconds; without it run 600, open 20, wait 15, check and click 2",
    "region": "[x, y, width, height], the part that counts",
    "path": "Points [x, y] to pass through",
    "dy": "Notches down",
    "dx": "Notches right",
    "keys": "e.g. ctrl+s, or a row of them: ctrl+a delete 7 shift+g",
    "text": "To type, to open, or to click on instead of x and y",
    "arguments": "For the program an open step starts",
    "seconds": "How long listen records what plays, beside the steps after it",
}


known_places = deferred("kohakuterrarium.computer.places.known:known_places")


@register_builtin("computer_do")
class ComputerDoTool(ComputerTool):
    """Do steps in order, ending early at the first that fails or does not hold.

    A list that ends early is an answer, not an error: an error loses its picture.
    """

    arguments = ("steps", "on_new_window")

    def __init__(
        self,
        places: Callable[[], tuple[str, ...]] | None = None,
        *,
        kinds: Callable[[], frozenset[str]] | None = None,
        config: ToolConfig | None = None,
    ) -> None:
        super().__init__(places, config=config)
        self._kinds = kinds

    @property
    def tool_name(self) -> str:
        return "computer_do"

    @property
    def description(self) -> str:
        return (
            "Do a list of steps on the screen of your computer. Use it to work there: "
            "put the steps of one intent in one call; returns a new picture."
        )

    def properties(self) -> dict[str, Any]:
        there = self._kinds() if self._kinds is not None else frozenset(KINDS)
        fields = {name for kind in there for name in KINDS[kind].fields}
        return {
            "steps": {
                "type": "array",
                "description": "Any number, done in order; ends early where one fails. "
                "The picture after them waits until the screen is still, 1.5 s at most",
                "items": {
                    "type": "object",
                    "properties": {
                        "do": {
                            "type": "string",
                            "enum": [kind for kind in KINDS if kind in there],
                        },
                        **{name: _field(name) for name in FIELDS if name in fields},
                    },
                    "required": ["do"],
                },
            },
            "on_new_window": {
                "type": "string",
                "enum": [STOP, GO],
                "description": "When a window opens that no wait or check follows",
            },
        }

    def get_parameters_schema(self) -> dict[str, Any]:
        return {**super().get_parameters_schema(), "required": ["steps"]}

    def touches(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> list[tuple[str, Any]]:
        access = computer_access(context)
        places = access.places() if access is not None else ()
        name = str(args.get(PLACE_ARG) or "") or next(iter(places), "")
        place = known_places().get(name)
        given = own_list(args, COMPUTER)
        steps = given.get("steps") or given.get("content")
        return list(reach_of(steps, place is None or place.features.walled))

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None, **kwargs: Any
    ) -> ToolResult:
        return await super()._execute(own_list(args, COMPUTER), context, **kwargs)

    async def work(
        self,
        session: "ComputerSession",
        args: dict[str, Any],
        reader: Reader,
        tell: "Tell",
    ) -> ToolResult:
        steps = args.get("steps") or args.get("content")
        if not steps:
            raise ArgumentError(
                'steps is required, e.g. [{"do": "click", "x": 400, "y": 300}]'
            )
        on_new_window = text_arg(args, "on_new_window") or STOP
        if on_new_window not in (STOP, GO):
            raise ArgumentError(f"on_new_window must be {STOP} or {GO}")
        done = await session.do(
            steps, on_new_window=on_new_window, words=not reader.sees, tell=tell
        )
        report = done.report
        return await self.answer(
            session,
            _told(report),
            done.look,
            reader,
            extra=report.pictures,
            sounds=report.sounds,
        )


def _field(name: str) -> dict[str, Any]:
    kind = FIELDS[name]
    if kind == CONDITION:
        return (
            {**_CONDITION, "description": "As in until"}
            if name == "that"
            else _CONDITION
        )
    field = dict(_TYPES.get(kind, {"type": "string"}))
    if name == "button":
        field["enum"] = list(BUTTONS)
    if name == "language":
        field["enum"] = list(LANGUAGES)
    if name in _NOTES:
        field["description"] = _NOTES[name]
    return field


def _told(report: "StepReport") -> list[str]:
    steps = "1 step" if report.done == 1 else f"{report.done} steps"
    lines = [f"{steps} done in {report.seconds:.1f} s."]
    if report.stopped:
        lines = [
            f"Stopped at step {report.stopped_at}: {report.stopped}",
            f"{steps} done before it; those after it were not.",
        ]
    lines += report.notes
    if report.opened:
        lines.append("Opened: " + "; ".join(t or "(no title)" for t in report.opened))
    if report.closed:
        lines.append("Closed: " + "; ".join(t or "(no title)" for t in report.closed))
    return lines
