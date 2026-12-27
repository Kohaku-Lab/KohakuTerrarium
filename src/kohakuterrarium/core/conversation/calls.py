"""Native tool calls as every wire format takes them.

Models write calls without an id, several with one id, names that no provider
takes back and arguments that are not a JSON object.
"""

import hashlib
import json
import re
from collections import Counter, defaultdict, deque
from collections.abc import Collection, Iterable
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.llm.base import NativeToolCall
from kohakuterrarium.llm.message import KT_CONTENT_KEY
from kohakuterrarium.llm.openai.helpers import TOOL_CALL_EXTRA_KEY
from kohakuterrarium.llm.stream.segments import KT_ASSISTANT_SEGMENTS
from kohakuterrarium.utils.wording.carried import clean_text, clean_values

# The strictest provider takes ids of nine letters and digits only.
ID_CHARS = 9
# Characters of unreadable arguments that stay in the conversation.
_KEPT_RAW = 1000
_LONGEST_NAME = 64
_ODD_IN_NAME = re.compile(r"[^a-zA-Z0-9_-]+")
_PROVIDER_STATE = (KT_CONTENT_KEY, TOOL_CALL_EXTRA_KEY, KT_ASSISTANT_SEGMENTS)

# Calls without a fault by their identity, each with what it said then.
SoundCalls = dict[int, tuple[dict[str, Any], tuple[Any, Any, Any]]]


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


def call_name(name: Any, known: Collection[str]) -> str:
    """``name`` if it is ``known``, else what every provider takes for it."""
    name = str(name or "")
    if name in known:
        return name
    return _ODD_IN_NAME.sub("_", name)[:_LONGEST_NAME] or "unknown"


def read_arguments(raw: Any) -> tuple[str, dict[str, Any], bool]:
    """Arguments as valid JSON text, as a dict, and whether they could be read."""
    if isinstance(raw, dict):
        raw = json.dumps(raw)
    text = clean_text(str(raw or "")).strip()
    if not text or text == "null":
        return "{}", {}, True
    try:
        value = json.loads(text, parse_constant=_no_such_constant)
    except (ValueError, RecursionError):
        value, text = _lenient(text)
    if isinstance(value, dict):
        if set(value) != {"_raw"}:
            return text, clean_values(value), True
        # What a provider module makes of arguments it cannot read.
        text = str(value["_raw"])
    kept = {"_raw": text[:_KEPT_RAW]}
    return json.dumps(kept, ensure_ascii=False), kept, False


def _lenient(text: str) -> tuple[Any, str]:
    """An object with raw line breaks in its strings, and it as valid JSON."""
    try:
        value = json.loads(text, strict=False, parse_constant=_no_such_constant)
    except (ValueError, RecursionError):
        return None, text
    return value, json.dumps(value, ensure_ascii=False)


def _no_such_constant(name: str) -> None:
    raise ValueError(f"{name} is not JSON")


def named_alike(
    fields: dict[str, Any], calls: list[NativeToolCall], read: list[NativeCall]
) -> dict[str, Any]:
    """Provider state in ``fields`` with the ids, names and inputs of ``read``."""
    if all(
        call.id == own.id and call.name == own.name and call.arguments == own.arguments
        for call, own in zip(calls, read)
    ):
        return fields
    fields = deepcopy(fields)
    blocks = _by_id(calls, read)
    for block in fields.get(KT_CONTENT_KEY) or ():
        if not isinstance(block, dict) or block.get("type") != "tool_use":
            continue
        if named := blocks.get(str(block.get("id") or "")):
            own = named.popleft()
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
    refs = _by_id(calls, read)
    for segment in fields.get(KT_ASSISTANT_SEGMENTS) or ():
        if segment.get("type") == "tool_call_ref":
            if named := refs.get(segment.get("call_id") or ""):
                segment["call_id"] = named.popleft().id
    return fields


def _by_id(
    calls: list[NativeToolCall], read: list[NativeCall]
) -> dict[str, deque[NativeCall]]:
    """The repaired calls under the ids the model gave them, in order."""
    found: dict[str, deque[NativeCall]] = defaultdict(deque)
    for call, own in zip(calls, read):
        found[str(call.id or "")].append(own)
    return found


def _said(call: dict[str, Any]) -> tuple[Any, Any, Any]:
    """The id, the name and the arguments of a call as they are saved."""
    function = call.get("function") or {}
    return call.get("id"), function.get("name"), function.get("arguments")


def sendable_calls(
    messages: Iterable[dict[str, Any]],
    known: Collection[str],
    sound: SoundCalls | None = None,
) -> list[dict[str, Any]]:
    """Wire messages whose calls every provider takes, for one saved with faults.

    Each result follows the call it answers; one without a call is left out. The
    same messages always become the same, and one without a fault stays the same
    object. ``known`` are the names that may stay as they are. ``sound`` holds, by their
    identity, the calls found without a fault for the next request of these messages.
    """
    ids, before = _Ids(), dict(sound or {})
    if sound is None:
        sound = {}
    sound.clear()
    waiting: dict[str, deque[str]] = {}
    out: list[dict[str, Any]] = []
    for message in messages:
        role = message.get("role")
        if role == "tool":
            given = str(message.get("tool_call_id") or "")
            if not waiting.get(given):
                continue
            own = waiting[given].popleft()
            if own != given:
                message = {**message, "tool_call_id": own}
        elif role in ("assistant", "user"):
            waiting = {}
            if role == "assistant" and message.get("tool_calls"):
                calls = message["tool_calls"]
                known_well = [before.get(id(one)) for one in calls]
                said = [(one, _said(one)) for one in calls]
                if known_well == said and ids.take(calls):
                    sound.update({id(one[0]): one for one in said})
                    waiting = {one["id"]: deque([one["id"]]) for one in calls}
                else:
                    message, waiting = _sendable(message, ids, known, sound)
        out.append(message)
    return out


def _sendable(
    message: dict[str, Any],
    ids: "_Ids",
    known: Collection[str],
    sound: SoundCalls,
) -> tuple[dict[str, Any], dict[str, deque[str]]]:
    """An assistant message with sound calls, and their ids by the ones they had.

    A call that every model takes as it is goes into ``sound``.
    """
    calls: list[NativeToolCall] = []
    read: list[NativeCall] = []
    for call in message["tool_calls"]:
        function = call.get("function") or {}
        given = NativeToolCall(
            id=str(call.get("id") or ""),
            name=function.get("name"),
            arguments=function.get("arguments"),
        )
        arguments, args, readable = read_arguments(given.arguments)
        calls.append(given)
        read.append(
            NativeCall(
                ids.own(given.id),
                call_name(given.name, known),
                arguments,
                args,
                "" if readable else "unreadable",
            )
        )
    for call, own in zip(message["tool_calls"], read):
        if _said(call) == (own.id, call_name(own.name, ()), own.arguments):
            sound[id(call)] = call, _said(call)
    waiting = {
        given: deque(own.id for own in owns)
        for given, owns in _by_id(calls, read).items()
    }
    state = {key: message[key] for key in _PROVIDER_STATE if key in message}
    named = named_alike(state, calls, read)
    if named is not state:
        message = {
            **message,
            **named,
            "tool_calls": [
                {**call, **own.announced()}
                for call, own in zip(message["tool_calls"], read)
            ],
        }
    return message, waiting


class _Ids:
    """Gives every call of a conversation an id of its own, the same each time."""

    def __init__(self) -> None:
        self._used: set[str] = set()
        self._seen: Counter[str] = Counter()

    def take(self, calls: list[dict[str, Any]]) -> bool:
        """Use the ids of sound ``calls`` as they are; False when one is taken."""
        given = {call["id"] for call in calls}
        if len(given) < len(calls) or not self._used.isdisjoint(given):
            return False
        self._used |= given
        return True

    def own(self, given: str) -> str:
        own = clean_text(given)
        while not own or own in self._used:
            self._seen[given] += 1
            text = f"{self._seen[given]}:{given}".encode("utf-8", "replace")
            own = hashlib.sha256(text).hexdigest()[:ID_CHARS]
        self._used.add(own)
        return own
