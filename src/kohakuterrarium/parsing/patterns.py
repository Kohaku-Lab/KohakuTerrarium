"""Parse structured tags and map their content into action arguments."""

import html
import re
from dataclasses import dataclass, field

from kohakuterrarium.parsing.format import BRACKET_FORMAT, ToolCallFormat

# Tools with non-generic body parameters need an explicit content target.
DEFAULT_CONTENT_ARG_MAP: dict[str, str] = {
    "ask": "text",
    "ask_user": "question",
    "bash": "command",
    "python": "code",
    "edit": "diff",
    "write": "content",
    "read": "path",
    "glob": "pattern",
    "grep": "pattern",
    "tree": "path",
    "send_message": "message",
    "send_channel": "message",
    "group_send": "message",
    "info": "tool_name",
    "read_job": "job_id",
}

# Body arguments that are one line, so what stands below them is not part of them.
ONE_LINE_ARGS: frozenset[str] = frozenset({"path", "pattern", "tool_name", "job_id"})

# Commands bypass the tool registry and execute at the framework level.
DEFAULT_COMMANDS: set[str] = {"info", "read_job", "jobs", "wait"}

DEFAULT_SUBAGENT_TAGS: set[str] = {"agent"}


@dataclass
class ParserConfig:
    """Configure recognized actions and tool-call syntax."""

    # Registries populate these sets before parsing begins.
    known_tools: set[str] = field(default_factory=set)
    known_subagents: set[str] = field(
        default_factory=lambda: DEFAULT_SUBAGENT_TAGS.copy()
    )
    known_commands: set[str] = field(default_factory=lambda: DEFAULT_COMMANDS.copy())
    known_outputs: set[str] = field(default_factory=set)

    content_arg_map: dict[str, str] = field(
        default_factory=lambda: DEFAULT_CONTENT_ARG_MAP.copy()
    )

    tool_format: ToolCallFormat = field(default_factory=lambda: BRACKET_FORMAT)


ATTR_PATTERN = re.compile(r"""([a-zA-Z_][a-zA-Z0-9_]*)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
# What XML can only write as an entity inside an attribute.
_ENTITY = re.compile(r"&(?:quot|apos|lt|gt|amp);")


def parse_attributes(attr_string: str) -> dict[str, str]:
    """Return the quoted attributes of an opening tag."""
    return {
        name: _ENTITY.sub(lambda found: html.unescape(found[0]), double or single)
        for name, double, single in ATTR_PATTERN.findall(attr_string)
    }


def is_tool_tag(tag_name: str, known_tools: set[str] | None = None) -> bool:
    """Return whether the active tool registry contains the tag name."""
    if known_tools is None:
        return False
    return tag_name in known_tools


def is_subagent_tag(tag_name: str, known_subagents: set[str] | None = None) -> bool:
    """Return whether the tag invokes a configured sub-agent."""
    tags = known_subagents if known_subagents is not None else DEFAULT_SUBAGENT_TAGS
    return tag_name in tags


def is_command_tag(tag_name: str, known_commands: set[str] | None = None) -> bool:
    """Return whether the tag names a framework command."""
    cmds = known_commands if known_commands is not None else DEFAULT_COMMANDS
    return tag_name in cmds


def is_output_tag(
    tag_name: str, known_outputs: set[str] | None = None
) -> tuple[bool, str]:
    """Validate an ``output_<target>`` tag and return its target name."""
    if not tag_name.startswith("output_"):
        return False, ""

    target = tag_name[7:]
    if not target:
        return False, ""

    if known_outputs is not None and target not in known_outputs:
        return False, ""

    return True, target
