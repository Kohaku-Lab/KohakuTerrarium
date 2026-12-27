"""What the user hears about a tool, a plugin or another part from outside KT."""

from typing import Any

from kohakuterrarium.core.conversation.file_note import file_note_text
from kohakuterrarium.core.recovery.budget import tell_note
from kohakuterrarium.packages.installed.at_fault import package_of
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.loop_steps import Tell

in_all_languages = deferred("kohakuterrarium.core.config.words:in_all_languages")

logger = get_logger(__name__)


def tell_or_keep(agent: Any, note: dict[str, Any]) -> None:
    """Show ``note`` in the session; before the first event it is a note of the config."""
    text = file_note_text(note)
    if said := in_all_languages(str(note.get("error") or "")):
        note = {**note, "said": said}
    if agent.has_started:
        tell_note(agent.output_router, note)
    elif text not in agent.config_notes:
        agent.config_notes.append(text)


def teller(agent: Any) -> Tell:
    """What tells the user of ``agent`` a note, with the package its part is from."""

    def tell(note: dict[str, Any], about: Any) -> None:
        try:
            if package := package_of(about):
                note = {**note, "package": package}
            logger.warning(file_note_text(note), agent_name=agent.config.name)
            tell_or_keep(agent, note)
        except Exception:
            logger.warning("A note about a part was not told", exc_info=True)

    return tell


def wire_part_notes(agent: Any) -> None:
    """Have every part that runs code from outside KT tell its notes to the user."""
    tell = teller(agent)
    agent.executor.tell_note = tell
    agent.trigger_manager.tell_note = tell
    agent.output_router.tell_note = tell


__all__ = [
    "tell_or_keep",
    "teller",
    "wire_part_notes",
]
