"""What a model is told after an answer that broke by itself, so that it goes on."""

from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.recovery.lost_call import ends_in_lost_call
from kohakuterrarium.core.recovery.outage import go_on_event
from kohakuterrarium.errors import CutCallError, CutThoughtError
from kohakuterrarium.session.history.inbound import CALL_CUT, CALL_LOST, THOUGHT_CUT
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_LOST_CALL = (
    "[A tool call of your last answer did not arrive: its marks came as plain text, and "
    "nothing has run. Make the call again. If you meant none, finish your answer.]"
)
_CUT_THOUGHT = (
    "[Your last answer reached its output limit while you were still thinking. No word "
    "and no call of it has arrived. Go on in smaller steps: think briefly, make the next "
    "call soon, and write down what you find out as you go.]"
)


class BrokenAnswers:
    """Has a model go on after a broken answer, but not after a second one in a row.

    Broken is one that the output limit cut inside a call or a thought, and one that
    ends in the marks of a call that did not arrive as one.
    """

    def __init__(self) -> None:
        self._told = False

    def answered(self, text: str, *, called: bool) -> str:
        """An answer came to its end: the words for the model when its call is lost."""
        lost = not called and ends_in_lost_call(text)
        told, self._told = self._told, lost
        if not lost or told:
            return ""
        logger.warning("A tool call came as text; the model is told", end=text[-200:])
        return _LOST_CALL

    def may_go_on(self, fault: BaseException | None) -> bool:
        """Whether the model is to be asked again after ``fault``."""
        return isinstance(fault, CutCallError | CutThoughtError) and not self._told

    def tell(self, fault: CutCallError | CutThoughtError) -> str:
        """The words for the model; what a call began and ended with is logged."""
        self._told = True
        if isinstance(fault, CutThoughtError):
            logger.warning("A thought was cut at the output limit; the model is told")
            return _CUT_THOUGHT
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

    def event(self, fault: CutCallError | CutThoughtError) -> TriggerEvent:
        """What a creature reads."""
        if isinstance(fault, CutThoughtError):
            return go_on_event(THOUGHT_CUT, self.tell(fault), "a thought was cut")
        return go_on_event(CALL_CUT, self.tell(fault), "a tool call was cut")


def lost_call_event(text: str) -> TriggerEvent:
    """What a creature reads after a call that did not arrive."""
    return go_on_event(CALL_LOST, text, "a tool call did not arrive")


__all__ = ["BrokenAnswers", "lost_call_event"]
