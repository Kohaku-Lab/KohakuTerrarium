"""What a model is told whose tool call was cut at the output limit."""

from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.recovery.outage import go_on_event
from kohakuterrarium.errors import CutCallError
from kohakuterrarium.session.history.inbound import CALL_CUT
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class CutCalls:
    """Has a model go on after a cut call, but not after a second one in a row."""

    def __init__(self) -> None:
        self._told = False

    def answered(self) -> None:
        """An answer came whole."""
        self._told = False

    def may_go_on(self, fault: BaseException | None) -> bool:
        """Whether the model is to be asked again after ``fault``."""
        return isinstance(fault, CutCallError) and not self._told

    def tell(self, fault: CutCallError) -> str:
        """The words for the model; what the call began and ended with is logged."""
        self._told = True
        logger.warning(
            "A tool call was cut at the output limit; the model is told",
            tool=fault.tool,
            characters=fault.size,
            start=fault.start,
            end=fault.end,
        )
        called = f"`{fault.tool}`" if fault.tool else "a tool"
        return (
            "[Your last answer reached its output limit while you wrote the arguments of "
            f"{called}, after {fault.size:,} characters. No call of that answer has run. "
            "If you were repeating yourself, begin that call anew. Otherwise do the work "
            "in several smaller calls.]"
        )

    def event(self, fault: CutCallError) -> TriggerEvent:
        """What a creature reads."""
        return go_on_event(CALL_CUT, self.tell(fault), "a tool call was cut")


__all__ = ["CutCalls"]
