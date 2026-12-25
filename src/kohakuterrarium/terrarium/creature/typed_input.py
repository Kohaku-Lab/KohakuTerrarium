"""What a person typed into an attached client: a command, a skill or a message."""

from typing import Any

from kohakuterrarium.modules.user_command.base import parse_slash_command
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.creature.ops import (
    agent_execute_command,
    find_user_command,
)
from kohakuterrarium.utils.wording.language import DEFAULT


def typed_text(content: Any) -> Any:
    """Return a slash line sent as one text part as a string.

    Content with a file, a picture or a second part stays as it is.
    """
    if not isinstance(content, list) or len(content) != 1:
        return content
    part = content[0]
    if not isinstance(part, dict) or part.get("type") != "text":
        return content
    text = part.get("text")
    return text if isinstance(text, str) and text.startswith("/") else content


def is_typed_command(agent: Any, content: Any) -> bool:
    """Whether the input names a user command of the creature.

    Skills and unknown names are messages.
    """
    if not isinstance(content, str) or not content.startswith("/"):
        return False
    name, _ = parse_slash_command(content)
    return find_user_command(agent, name) is not None


async def run_typed_command(
    agent: Any,
    text: str,
    *,
    creature_id: str,
    authority: CommandAuthority,
    service: Any = None,
    engine: Any = None,
    language: str = DEFAULT,
) -> dict[str, Any]:
    """Run a typed command and return the activity frame that answers it."""
    name, args = parse_slash_command(text)
    result = await agent_execute_command(
        agent,
        name,
        args,
        service=service,
        engine=engine,
        creature_id=creature_id,
        principal=authority.principal,
        is_operator=authority.is_operator,
        folders=authority.open_here,
        language=language,
        typed=text,
    )
    failed = result["error"]
    return {
        "type": "activity",
        "activity_type": "command_error" if failed else "command_result",
        "name": name,
        "command": text,
        "detail": failed or result["output"],
        "data": result.get("data"),
        "answer_id": result.get("answer_id", ""),
    }
