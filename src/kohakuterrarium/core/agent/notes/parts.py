"""What the user hears about a tool, a plugin or another part from outside KT."""

from typing import Any

from kohakuterrarium.core.conversation.file_note import file_note_text
from kohakuterrarium.core.recovery.budget import tell_note
from kohakuterrarium.packages.gone import lost_limits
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
    if agent._consumer_task is not None:
        tell_note(agent.output_router, note)
    elif text not in agent.config_notes:
        agent.config_notes.append(text)


def _is_set(agent: Any, place: str) -> bool:
    """Whether ``place`` (``plugin.option.step``) sets a limit and its plugin is on.

    Of a limit in two steps, ``soft`` and ``hard``, only the second one holds.
    """
    name, _, option = place.partition(".")
    option, _, step = option.partition(".")
    plugin = agent.plugins.get_plugin(name) if agent.plugins else None
    if plugin is None or not agent.plugins.is_enabled(name):
        return False
    value = plugin.get_options().get(option)
    match value:
        case {}:
            return bool(value.get(step or "hard", value.get("limit")))
        case [_, hard]:
            return bool(hard)
    return bool(value)


def check_lost_limits(agent: Any) -> None:
    """Say first which limits hold no more, except those that are set at their new place."""
    for note, place in getattr(agent, "lost_limits", {}).items():
        told = note in agent.config_notes
        if _is_set(agent, place):
            if told:
                agent.config_notes.remove(note)
        elif not told:
            logger.warning(note, agent_name=agent.config.name)
            agent.config_notes.insert(0, note)


def tell_lost_limits(agent: Any, plugin: str, options: Any) -> bool:
    """Note the limits in ``options`` of a ``plugin`` that is gone; whether there are any."""
    lost = lost_limits(plugin, options)
    agent.lost_limits.update(lost)
    check_lost_limits(agent)
    return bool(lost)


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
    "check_lost_limits",
    "tell_or_keep",
    "tell_lost_limits",
    "teller",
    "wire_part_notes",
]
