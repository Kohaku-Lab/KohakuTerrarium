"""What was asked beside the conversation (``/btw``), as it happens and from the history."""

from typing import TYPE_CHECKING, Any

from kohakuterrarium.builtins.command_words.turn_error import (
    beside_started,
    beside_title,
    said_beside,
)
from kohakuterrarium.terminal.ktui.format import one_line

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.view.drawn import Recorded
    from kohakuterrarium.terminal.ktui.view.view import CreatureView

LINE = 160


def side_goes_on(view: "CreatureView | Recorded", data: dict[str, Any]) -> None:
    """It works on a question, so no limit holds it."""
    if view.more == data.get("job_id"):
        view.more = False


def tell_started(
    view: "CreatureView | Recorded", question: str, data: dict[str, Any]
) -> None:
    side_goes_on(view, data)
    dot = "" if question else " ·"
    line = f"{beside_title(data)}{dot} {beside_started(question)}"
    view.aside("notice", one_line(line, LINE), "accent", None)


def tell_ended(
    view: "CreatureView | Recorded", answer: str, data: dict[str, Any]
) -> None:
    said = said_beside(answer, data, "/setup", "alt+m")
    if (data.get("stop_parts") or {}).get("more"):
        view.more = view.more or str(data.get("job_id") or "")
    view.aside("markdown_notice", beside_title(data), said, False)
