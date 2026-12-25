"""Build user-turn content for ``/<skill-name>`` invocations, and read the line back."""

import re

from kohakuterrarium.skills.registry import Skill

_HEADER = re.compile(r'Please follow the "([^"\n]+)" skill:\n\n')
_ARGUMENTS = "\n\nArguments the user provided: "


def build_user_skill_turn(skill: Skill, arguments: str) -> str:
    """Render skill instructions and append non-empty user arguments.

    The web chat reads the typed line back from this form
    (``features/chat/message/skillTurn.js``).
    """
    header = f'Please follow the "{skill.name}" skill:\n\n'
    body = skill.render_body(arguments).rstrip()
    arg_line = f"{_ARGUMENTS}{arguments}" if arguments else ""
    return f"{header}{body}{arg_line}"


def typed_line(text: str) -> str:
    """The line the user typed for a skill turn; any other text as it is."""
    if (header := _HEADER.match(text)) is None:
        return text
    _, found, arguments = text.rpartition(_ARGUMENTS)
    return f"/{header[1]} {arguments}" if found else f"/{header[1]}"
