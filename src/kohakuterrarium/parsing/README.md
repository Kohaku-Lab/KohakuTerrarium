# parsing/

Streaming state machine parser for LLM output. Detects tool calls, sub-agent
dispatches, framework commands, and output blocks from partial text chunks
as they arrive during LLM streaming. Supports two configurable format
families: bracket format (`[/tool]...@@arg=val...[tool/]`, default) and
XML format (`<tool arg="val">...</tool>`). The parser emits typed
`ParseEvent` objects consumed by the output router and the executor.

Plain text is emitted with the chunk it came in. Only a tail that can still become
the marker of a registered name is held, and the block of such a name until it closes.
Everything else is text exactly as written. A tag of an unregistered name opens a
block of text only where it stands first in its line: calls written inside such a
block, an example for instance, are not run. Within a line it is a word like any other,
and so is everywhere the tag of an HTML element that has no end tag (`<br>`, `<img>`).

## Files

| File               | Description                                                                                                                                                       |
| ------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `__init__.py`      | Re-exports parser, all event types, format config, pattern functions, and extraction helpers                                                                      |
| `state_machine.py` | `StreamParser` (incremental state machine), `ParserState` enum, `parse_full` (non-streaming convenience)                                                          |
| `events.py`        | Parse event types: `TextEvent`, `ToolCallEvent`, `SubAgentCallEvent`, `CommandEvent`, `CommandResultEvent`, `OutputCallEvent`, `BlockStartEvent`, `BlockEndEvent` |
| `format.py`        | `ToolCallFormat` dataclass, `BRACKET_FORMAT` and `XML_FORMAT` presets, `format_tool_call_example`                                                                 |
| `patterns.py`      | `ParserConfig`, tag detection functions (`is_tool_tag`, `is_subagent_tag`, `is_command_tag`, `is_output_tag`), attribute parsing, content-arg mapping             |

## Dependencies

- `kohakuterrarium.parsing.format` (internal, used by patterns and state_machine)
- No external kohakuterrarium dependencies (self-contained module)
