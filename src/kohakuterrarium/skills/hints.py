"""Tell the model of procedural skills that match files of the working folder."""

from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.conversation.slips import placed_slips
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.core.agent import Agent

logger = get_logger(__name__)

# Source and key of the slip.
SKILLS = "skills"
PATHS = "paths"


def inject_skill_path_hint(agent: "Agent") -> None:
    """Tell of the matching skills beside the user's message.

    The model reads it once: as long as its context has the same hint, nothing is
    added, and a hint that waits for a request goes when nothing matches any more.
    """
    registry = getattr(agent, "skills", None)
    scanner = getattr(agent, "skill_path_scanner", None)
    controller = getattr(agent, "controller", None)
    if controller is None:
        return
    if (waiting := agent.waiting_slip(SKILLS, PATHS)) is not None:
        agent.withdraw_slip(waiting.id)
    if registry is None or scanner is None:
        return
    if len(registry) == 0:
        return
    cwd = Path(agent.executor._working_dir) if agent.executor else Path.cwd()
    try:
        matched = scanner.matching_skills(registry, cwd)
    except Exception as exc:
        logger.debug("Skill path scan failed", error=str(exc), exc_info=True)
        return
    if not matched:
        return
    hint = scanner.format_hint(matched)
    if hint and hint != _last_hint(controller.conversation.get_messages()):
        agent.add_slip(hint, source=SKILLS, key=PATHS)


def _last_hint(messages: list[Any]) -> str:
    """The hint that the model read last and still has."""
    for message in reversed(messages):
        for slip in reversed(placed_slips(message.metadata)):
            if slip.source == SKILLS and slip.key == PATHS:
                return slip.text
    return ""
