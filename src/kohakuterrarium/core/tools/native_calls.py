"""The tool calls of a provider's answer, safe to run, to keep and to send back.

Models write calls without an id, several with one id, names that no provider
takes back and arguments that are not a JSON object. What goes into the
conversation is valid in every wire format, whatever the model wrote.
"""

import json
import re
import uuid
from collections import defaultdict, deque
from collections.abc import Iterable
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.llm.base import NativeToolCall
from kohakuterrarium.llm.message import KT_CONTENT_KEY
from kohakuterrarium.llm.openai.helpers import TOOL_CALL_EXTRA_KEY
from kohakuterrarium.llm.stream.segments import KT_ASSISTANT_SEGMENTS
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.text import clean_text, clean_values

logger = get_logger(__name__)

NOT_AN_OBJECT = (
    "Not run: the arguments of this call are not a complete JSON object. The "
    "answer may have been cut off. Send the call again with complete arguments."
)
# Characters of unreadable arguments that stay in the conversation.
_KEPT_RAW = 1000
_LONGEST_NAME = 64
# The strictest provider takes ids of nine letters and digits only.
_ID_CHARS = 9
_ODD_IN_NAME = re.compile(r"[^a-zA-Z0-9_-]+")


@dataclass(slots=True)
class NativeCall:
    """One call; with a ``fault`` it is answered with that and does not run."""

    id: str
    name: str
    arguments: str
    args: dict[str, Any]
    fault: str = ""

    def announced(self) -> dict[str, Any]:
        """The call as the assistant message carries it."""
        return {
            "id": self.id,
            "type": "function",
            "function": {"name": self.name, "arguments": self.arguments},
        }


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
    known = registry.callable_names().union(registry.list_subagents())
    read: list[NativeCall] = []
    for call in calls:
        call_id = clean_text(str(call.id or ""))
        while not call_id or call_id in used:
            call_id = uuid.uuid4().hex[:_ID_CHARS]
        used.add(call_id)
        name = str(call.name or "")
        if name not in known:
            name = _ODD_IN_NAME.sub("_", name)[:_LONGEST_NAME] or "unknown"
        arguments, args, fault = _read_arguments(call.arguments)
        if fault:
            logger.warning("Tool call with unreadable arguments", tool_name=name)
        read.append(NativeCall(call_id, name, arguments, args, fault))
    return read, _named_alike(extra_fields, calls, read)


def _read_arguments(raw: Any) -> tuple[str, dict[str, Any], str]:
    """Arguments as valid JSON text, as a dict, and what is wrong with them."""
    if isinstance(raw, dict):
        raw = json.dumps(raw)
    text = clean_text(str(raw or "")).strip()
    if not text or text == "null":
        return "{}", {}, ""
    try:
        value = json.loads(text, parse_constant=_no_such_constant)
    except (ValueError, RecursionError):
        value, text = _lenient(text)
    if isinstance(value, dict):
        if set(value) != {"_raw"}:
            return text, clean_values(value), ""
        # What a provider module makes of arguments it cannot read.
        text = str(value["_raw"])
    kept = {"_raw": text[:_KEPT_RAW]}
    return json.dumps(kept, ensure_ascii=False), kept, NOT_AN_OBJECT


def _lenient(text: str) -> tuple[Any, str]:
    """An object with raw line breaks in its strings, and it as valid JSON."""
    try:
        value = json.loads(text, strict=False, parse_constant=_no_such_constant)
    except (ValueError, RecursionError):
        return None, text
    return value, json.dumps(value, ensure_ascii=False)


def _no_such_constant(name: str) -> None:
    raise ValueError(f"{name} is not JSON")


def _named_alike(
    fields: dict[str, Any], calls: list[NativeToolCall], read: list[NativeCall]
) -> dict[str, Any]:
    """Provider state in ``fields`` with the ids, names and inputs of ``read``."""
    if all(
        call.id == own.id and call.name == own.name and call.arguments == own.arguments
        for call, own in zip(calls, read)
    ):
        return fields
    fields = deepcopy(fields)
    waiting: dict[str, deque[NativeCall]] = defaultdict(deque)
    for call, own in zip(calls, read):
        waiting[str(call.id or "")].append(own)
    blocks = [
        block
        for block in fields.get(KT_CONTENT_KEY) or ()
        if isinstance(block, dict) and block.get("type") == "tool_use"
    ]
    for block, own in zip(blocks, read):
        block["id"], block["name"] = own.id, own.name
        if own.fault or not isinstance(block.get("input"), dict):
            block["input"] = own.args
    extras = fields.get(TOOL_CALL_EXTRA_KEY)
    if isinstance(extras, dict):
        fields[TOOL_CALL_EXTRA_KEY] = {
            own.id: deepcopy(extras[str(call.id or "")])
            for call, own in zip(calls, read)
            if str(call.id or "") in extras
        }
    for segment in fields.get(KT_ASSISTANT_SEGMENTS) or ():
        if segment.get("type") == "tool_call_ref":
            if named := waiting.get(segment.get("call_id") or ""):
                segment["call_id"] = named.popleft().id
    return fields
