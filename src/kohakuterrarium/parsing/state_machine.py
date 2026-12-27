"""Parse structured LLM output incrementally across arbitrary chunk boundaries."""

from enum import Enum, auto
from itertools import chain

from kohakuterrarium.parsing.events import (
    CommandEvent,
    OutputCallEvent,
    ParseEvent,
    SubAgentCallEvent,
    TextEvent,
    ToolCallEvent,
)
from kohakuterrarium.parsing.format import ToolCallFormat
from kohakuterrarium.parsing.patterns import (
    ONE_LINE_ARGS,
    ParserConfig,
    is_command_tag,
    is_output_tag,
    is_subagent_tag,
    is_tool_tag,
    parse_attributes,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class ParserState(Enum):
    """Track partial tags and block content across stream chunks."""

    NORMAL = auto()
    MAYBE_OPEN = auto()
    OPEN_SLASH = auto()
    IN_OPEN_NAME = auto()
    IN_OPEN_ATTRS = auto()
    IN_BLOCK = auto()
    MAYBE_CLOSE = auto()
    IN_CLOSE_NAME = auto()
    EXPECT_CLOSE_SLASH = auto()
    IN_SELF_CLOSING = auto()


_INSIDE = frozenset(
    {
        ParserState.IN_BLOCK,
        ParserState.MAYBE_CLOSE,
        ParserState.IN_CLOSE_NAME,
        ParserState.EXPECT_CLOSE_SLASH,
    }
)

# HTML tags without an end tag; one of these opens no block unless it is a call.
_NEVER_ENDS = frozenset(
    "area base br col embed hr img input link meta source track wbr".split()
)


def _in_name(char: str) -> bool:
    return char.isalnum() or char == "_"


class StreamParser:
    """Convert streamed bracket, XML, or custom blocks into parse events.

    Plain text leaves with the chunk it came in; only what can still become a marker
    or a call is held. A name that nothing answers to is plain text. Only where its tag
    stands first in a line it opens a block, and what is written inside that is not a
    call. Call :meth:`flush` after the final chunk so incomplete markers become text.
    """

    def __init__(self, config: ParserConfig | None = None):
        self.config = config or ParserConfig()
        self._fmt: ToolCallFormat = self.config.tool_format
        self._reset()

    def _reset(self) -> None:
        """Restore the parser to its initial stream state."""
        # plain text that no event carries yet
        self.text_buffer = ""
        # nothing but blanks stands before the next character in its line, or before
        # the marker being read
        self._line_begins = True
        self._first_in_line = True
        self._leave_block()

    def _leave_block(self) -> None:
        self.state = ParserState.NORMAL
        self.name_buffer = ""
        self.block_buffer = ""
        self.current_name = ""
        self.attrs_buffer = ""
        # the quote an attribute value stands in: neither ``>`` nor ``/`` ends a tag there
        self._quote = ""
        self.inline_args: dict[str, str] = {}
        # the marker being read, and the opening one of the current block, as written
        self._held = ""
        self._opening = ""
        # the marker or block has a name that nothing answers to: it is text already
        self._plain = False

    def feed(self, chunk: str) -> list[ParseEvent]:
        """Consume one stream chunk and return its events and its plain text."""
        if self.state is ParserState.NORMAL and self._fmt.start_char not in chunk:
            self.text_buffer += chunk
            _, line, rest = chunk.rpartition("\n")
            if rest.strip():
                self._line_begins = False
            elif line:
                self._line_begins = True
            return self._take_text()

        events: list[ParseEvent] = []

        for char in chunk:
            events.extend(self._process_char(char))
            if char == "\n":
                self._line_begins = True
            elif not char.isspace():
                self._line_begins = False

        return events + self._take_text()

    def flush(self) -> list[ParseEvent]:
        """Emit incomplete content as text and reset the parser."""
        if self.state in _INSIDE and not self._plain:
            logger.warning(
                "Unclosed block at end of stream", block_name=self.current_name
            )
            self.text_buffer += self._opening + self.block_buffer
        self.text_buffer += self._held
        events = self._take_text()
        self._reset()
        return events

    def _take_text(self) -> list[ParseEvent]:
        text, self.text_buffer = self.text_buffer, ""
        return [TextEvent(text)] if text else []

    def _process_char(self, char: str) -> list[ParseEvent]:
        """Advance the state machine by one character."""
        match self.state:
            case ParserState.NORMAL:
                return self._handle_normal(char)
            case ParserState.MAYBE_OPEN:
                return self._handle_maybe_open(char)
            case ParserState.OPEN_SLASH:
                return self._handle_open_slash(char)
            case ParserState.IN_OPEN_NAME:
                return self._handle_in_open_name(char)
            case ParserState.IN_OPEN_ATTRS:
                return self._handle_in_open_attrs(char)
            case ParserState.IN_SELF_CLOSING:
                return self._handle_in_self_closing(char)
            case ParserState.IN_BLOCK:
                return self._handle_in_block(char)
            case ParserState.MAYBE_CLOSE:
                return self._handle_maybe_close(char)
            case ParserState.IN_CLOSE_NAME:
                return self._handle_in_close_name(char)
            case ParserState.EXPECT_CLOSE_SLASH:
                return self._handle_expect_close_slash(char)

    def _hold(self, char: str) -> None:
        """Take one character of a marker."""
        if self._plain:
            self.text_buffer += char
        else:
            self._held += char

    def _hold_name(self, char: str) -> None:
        """Take one character of an opening name."""
        self._hold(char)
        self.name_buffer += char
        if not self._plain and not self._may_begin(self.name_buffer):
            self._become_plain()

    def _become_plain(self) -> None:
        """Nothing answers to the name: a block of text, or within a line no block."""
        self.text_buffer += self._held
        if self._first_in_line:
            self._plain = True
            self._held = ""
        else:
            self._leave_block()

    def _not_opening(self, char: str) -> list[ParseEvent]:
        """What was held is text; ``char`` may begin the next marker."""
        self.text_buffer += self._held
        self._leave_block()
        return self._handle_normal(char)

    def _not_closing(self, char: str) -> list[ParseEvent]:
        """What was held belongs to the block; ``char`` may begin the next marker."""
        self.block_buffer += self._held
        self._held = self.name_buffer = ""
        self.state = ParserState.IN_BLOCK
        return self._handle_in_block(char)

    def _answers(self, name: str) -> bool:
        """Whether a block of this name is a call, a command or an output."""
        config = self.config
        return (
            is_output_tag(name, config.known_outputs)[0]
            or is_tool_tag(name, config.known_tools)
            or is_subagent_tag(name, config.known_subagents)
            or is_command_tag(name, config.known_commands)
        )

    def _may_begin(self, beginning: str) -> bool:
        """Whether a name that something answers to begins like this."""
        config = self.config
        names = chain(
            config.known_tools,
            config.known_subagents,
            config.known_commands,
            (f"output_{target}" for target in config.known_outputs),
        )
        return any(name.startswith(beginning) for name in names)

    def _handle_normal(self, char: str) -> list[ParseEvent]:
        """Take plain text or begin a possible opening tag."""
        if char == self._fmt.start_char:
            self._held = char
            self._first_in_line = self._line_begins
            self.state = ParserState.MAYBE_OPEN
        else:
            self.text_buffer += char
        return []

    def _handle_maybe_open(self, char: str) -> list[ParseEvent]:
        """Classify text following a possible opening delimiter."""
        if self._fmt.slash_means_open and char == "/":
            self._hold(char)
            self.state = ParserState.OPEN_SLASH
            return []
        if not self._fmt.slash_means_open and (char.isalpha() or char == "_"):
            self.state = ParserState.IN_OPEN_NAME
            self._hold_name(char)
            return []
        return self._not_opening(char)

    def _handle_open_slash(self, char: str) -> list[ParseEvent]:
        """Read the first bracket-format opening-tag name character."""
        if _in_name(char):
            self.state = ParserState.IN_OPEN_NAME
            self._hold_name(char)
            return []
        return self._not_opening(char)

    def _handle_in_open_name(self, char: str) -> list[ParseEvent]:
        """Read an opening tag name and transition into its block."""
        if char == self._fmt.end_char:
            return self._open_block(char)
        if char == " " and self._fmt.arg_style == "inline":
            self._hold(char)
            self.state = ParserState.IN_OPEN_ATTRS
            if not self._plain and not self._answers(self.name_buffer):
                self._become_plain()
            return []
        if _in_name(char):
            self._hold_name(char)
            return []
        return self._not_opening(char)

    def _handle_in_open_attrs(self, char: str) -> list[ParseEvent]:
        """Read inline attributes until the XML opening tag closes."""
        if not self._quote and char == self._fmt.end_char:
            return self._open_block(char)
        if self._quote:
            self._quote = "" if char == self._quote else self._quote
        elif char in "\"'" and self.attrs_buffer.rstrip().endswith("="):
            self._quote = char
        self._hold(char)
        if char == "/" and not self._quote:
            self.state = ParserState.IN_SELF_CLOSING
        else:
            self.attrs_buffer += char
        return []

    def _handle_in_self_closing(self, char: str) -> list[ParseEvent]:
        """Complete an XML self-closing tag or return its slash to attributes."""
        if char == self._fmt.end_char:
            events = self._open_block(char)
            if self.state is ParserState.IN_BLOCK:
                events += self._complete_block()
            return events
        # A slash only closes the tag when immediately followed by the delimiter.
        self._hold(char)
        self.attrs_buffer += "/" + char
        self.state = ParserState.IN_OPEN_ATTRS
        return []

    def _open_block(self, char: str) -> list[ParseEvent]:
        """The opening tag is complete with ``char``."""
        self._hold(char)
        if not self._plain and not self._answers(self.name_buffer):
            self._become_plain()
            if not self._plain:
                return []
        if self._plain and self.name_buffer.lower() in _NEVER_ENDS:
            self._leave_block()
            return []
        self.current_name, self.name_buffer = self.name_buffer, ""
        self.inline_args = parse_attributes(self.attrs_buffer)
        self.state = ParserState.IN_BLOCK
        self._opening, self._held = self._held, ""
        if self._plain:
            return []
        logger.debug("Block started", block_name=self.current_name)
        return []

    def _handle_in_block(self, char: str) -> list[ParseEvent]:
        """Take block content or begin a possible closing tag."""
        if char == self._fmt.start_char:
            self._hold(char)
            self.state = ParserState.MAYBE_CLOSE
        elif self._plain:
            self.text_buffer += char
        else:
            self.block_buffer += char
        return []

    def _handle_maybe_close(self, char: str) -> list[ParseEvent]:
        """Classify a possible closing delimiter inside block content.

        Nested blocks are unsupported, so an opening marker remains content.
        """
        if self._fmt.slash_means_open and _in_name(char):
            self.name_buffer = char
        elif self._fmt.slash_means_open or char != "/":
            return self._not_closing(char)
        self._hold(char)
        self.state = ParserState.IN_CLOSE_NAME
        return []

    def _handle_in_close_name(self, char: str) -> list[ParseEvent]:
        """Read and validate a closing tag name."""
        if _in_name(char):
            self._hold(char)
            self.name_buffer += char
            return []
        if self._fmt.slash_means_open and char == "/":
            self._hold(char)
            self.state = ParserState.EXPECT_CLOSE_SLASH
            return []
        if self._fmt.slash_means_open or char != self._fmt.end_char:
            return self._not_closing(char)
        return self._close_block(char)

    def _handle_expect_close_slash(self, char: str) -> list[ParseEvent]:
        """Finish or reject a bracket-format closing tag."""
        if char == self._fmt.end_char:
            return self._close_block(char)
        return self._not_closing(char)

    def _close_block(self, char: str) -> list[ParseEvent]:
        """A closing tag is complete with ``char``; one of another name is content."""
        if self.name_buffer == self.current_name:
            self._hold(char)
            return self._complete_block()
        if not self._plain:
            logger.warning(
                "Mismatched close marker",
                expected=self.current_name,
                got=self.name_buffer,
            )
        return self._not_closing(char)

    def _complete_block(self) -> list[ParseEvent]:
        """Classify a completed block, emit events, and reset block state."""
        name = self.current_name
        if self._plain:
            logger.warning("Unknown block type", block_name=name)
            self._leave_block()
            return []

        events = self._take_text()
        args, body = self._split_block(self.block_buffer)
        raw = self._build_raw(name, args, body)

        # Output tags take precedence over registries with overlapping names.
        is_output, output_target = is_output_tag(name, self.config.known_outputs)
        if is_output:
            events.append(OutputCallEvent(target=output_target, content=body, raw=raw))
            logger.debug("Parsed output block", target=output_target)

        elif is_tool_tag(name, self.config.known_tools):
            tool_args = self._tool_arguments(name, args, body)
            events.append(ToolCallEvent(name=name, args=tool_args, raw=raw))
            logger.debug("Parsed tool call", tool_name=name)

        elif is_subagent_tag(name, self.config.known_subagents):
            subagent_args = {"task": body.strip(), **args}
            events.append(SubAgentCallEvent(name=name, args=subagent_args, raw=raw))
            logger.debug("Parsed sub-agent call", subagent_type=name)

        else:
            events.append(CommandEvent(command=name, args=body.strip(), raw=raw))
            logger.debug("Parsed command", command=name)

        self._leave_block()
        return events

    def open_tool(self) -> tuple[str, int]:
        """The tool whose block is still open and the size of the block, else ``("", 0)``."""
        name = self.current_name
        outputs = self.config.known_outputs
        if (
            self.state not in _INSIDE
            or is_output_tag(name, outputs)[0]
            or not is_tool_tag(name, self.config.known_tools)
        ):
            return "", 0
        return name, len(self.block_buffer)

    def open_arguments(self) -> dict[str, str]:
        """The arguments of the open tool block as far as they are written."""
        args, body = self._split_block(self.block_buffer)
        return self._tool_arguments(self.current_name, args, body)

    def _split_block(self, content: str) -> tuple[dict[str, str], str]:
        if self._fmt.arg_style == "inline" and self.inline_args:
            return dict(self.inline_args), content.strip()
        return self._parse_block_content(content)

    def _tool_arguments(
        self, name: str, args: dict[str, str], body: str
    ) -> dict[str, str]:
        """``args`` with the body; explicit arguments take precedence over it."""
        if not body:
            return dict(args)
        return {self.config.content_arg_map.get(name, "content"): body, **args}

    def _parse_block_content(self, content: str) -> tuple[dict[str, str], str]:
        """Split leading argument lines from the remaining block body.

        A text argument that is begun on its line goes on with the body.
        """
        args: dict[str, str] = {}
        body_lines: list[str] = []
        in_args = True
        blank = 0
        prefix = self._fmt.arg_prefix
        kv_sep = self._fmt.arg_kv_sep

        for line in content.split("\n"):
            if in_args and line.strip() == "":
                blank += 1
                continue
            if in_args and prefix and line.startswith(prefix):
                blank = 0
                arg_content = line[len(prefix) :]
                if kv_sep in arg_content:
                    key, value = arg_content.split(kv_sep, 1)
                    args[key.strip()] = value.strip()
                else:
                    args[arg_content.strip()] = ""
            else:
                # Argument parsing stops permanently at the first body line.
                in_args = False
                body_lines.append(line)

        body = "\n".join(body_lines).rstrip()
        text_arg = self._text_argument()
        if body and text_arg in args:
            # Its own lines go on below it, or below the arguments after it.
            begun = args.pop(text_arg)
            whole = begun + "\n" * (blank + 1) + body if begun else body.strip()
            return {**args, text_arg: whole}, ""
        return args, body.strip()

    def _text_argument(self) -> str:
        """The argument of the open block that its body belongs to, if it is a text."""
        name = self.current_name
        if is_output_tag(name, self.config.known_outputs)[0]:
            return ""
        if is_tool_tag(name, self.config.known_tools):
            found = self.config.content_arg_map.get(name, "content")
            return "" if found in ONE_LINE_ARGS else found
        return "task" if is_subagent_tag(name, self.config.known_subagents) else ""

    def _build_raw(self, name: str, args: dict[str, str], body: str) -> str:
        """Reconstruct a completed block in its configured syntax."""
        sc = self._fmt.start_char
        ec = self._fmt.end_char

        if self._fmt.slash_means_open:
            parts = [f"{sc}/{name}{ec}"]
            prefix = self._fmt.arg_prefix
            kv_sep = self._fmt.arg_kv_sep
            for key, value in args.items():
                parts.append(f"{prefix}{key}{kv_sep}{value}")
            if body:
                parts.append(body)
            parts.append(f"{sc}{name}/{ec}")
            return "\n".join(parts)
        else:
            attr_parts = [f'{k}="{v}"' for k, v in args.items()]
            attrs_str = " " + " ".join(attr_parts) if attr_parts else ""
            if body:
                return f"{sc}{name}{attrs_str}{ec}{body}{sc}/{name}{ec}"
            else:
                return f"{sc}{name}{attrs_str}/{ec}"


def parse_full(text: str, config: ParserConfig | None = None) -> list[ParseEvent]:
    """Parse complete text by feeding and flushing a temporary stream parser."""
    parser = StreamParser(config)
    events = parser.feed(text)
    events.extend(parser.flush())
    return events
