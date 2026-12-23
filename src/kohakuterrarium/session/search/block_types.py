"""The kinds of searchable text blocks."""

# Index rows store the position of a type in this tuple.
BLOCK_TYPES = (
    "user",
    "text",
    "tool_call",
    "tool_result",
    "trigger",
    "channel",
    "subagent",
)
