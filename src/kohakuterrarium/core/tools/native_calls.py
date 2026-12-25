"""The tool calls of a provider's answer, safe to run, to keep and to send back.

What goes into the conversation is valid in every wire format, whatever the
model wrote.
"""

import uuid
from collections.abc import Iterable
from typing import Any

from kohakuterrarium.core.conversation.calls import (
    ID_CHARS,
    NativeCall,
    call_name,
    named_alike,
    read_arguments,
)
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.llm.base import NativeToolCall
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.wording.carried import clean_text

logger = get_logger(__name__)

NOT_AN_OBJECT = (
    "Not run: the arguments of this call are not a complete JSON object. The "
    "answer may have been cut off. Send the call again with complete arguments."
)


def read_native_calls(
    calls: Iterable[NativeToolCall],
    conversation: Conversation,
    registry: Registry,
    extra_fields: dict[str, Any],
) -> tuple[list[NativeCall], dict[str, Any]]:
    """The calls of one answer, and its provider state naming them alike."""
    calls = list(calls)
    if not calls:
        return [], extra_fields
    used = {
        call.get("id")
        for message in conversation.get_messages()
        for call in message.tool_calls or ()
    }
    known = registry.known_names()
    read: list[NativeCall] = []
    for call in calls:
        call_id = clean_text(str(call.id or ""))
        while not call_id or call_id in used:
            call_id = uuid.uuid4().hex[:ID_CHARS]
        used.add(call_id)
        name = call_name(call.name, known)
        arguments, args, readable = read_arguments(call.arguments)
        if not readable:
            logger.warning("Tool call with unreadable arguments", tool_name=name)
        fault = "" if readable else NOT_AN_OBJECT
        read.append(NativeCall(call_id, name, arguments, args, fault))
    return read, named_alike(extra_fields, calls, read)
