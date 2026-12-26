"""Searchable text blocks of recorded session events."""

import hashlib
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.core.events import EventType
from kohakuterrarium.session.history.inbound import JOBS_LOST, as_shown
from kohakuterrarium.session.history.record_json import PATH_FIELD, RecordEncoder
from kohakuterrarium.session.store.events.carried import INHERITED
from kohakuterrarium.utils.wording.answered import answered_in

TOOL_RESULT_INDEX_CHARS = 50_000
_TOOL_CALL_CHARS = 1_000
# Assistant text above this length is indexed paragraph by paragraph.
_PARAGRAPH_CHARS = 300
# Tools whose calls and results repeat what the history already holds.
SEARCH_TOOLS = frozenset({"search_history", "search_memory"})
# A path has a digest of its own; whose history a row is read in is not in the row.
_READERS_FIELDS = frozenset({PATH_FIELD, INHERITED})
_ROW_FIELDS = frozenset({"event_id", "ts"})


class Fingerprints:
    """Fingerprints of stored events; one instance serves a run of events.

    A branch path holds one pair per earlier turn and neighbouring events
    share one path list, so its digest is kept until another list comes along.
    """

    def __init__(self) -> None:
        self._encoder = RecordEncoder(sort_keys=True, default=str)
        self._path: Any = None
        self._path_digest = b""

    def of(self, event: dict) -> str:
        """The fingerprint of one event."""
        path = event.get(PATH_FIELD)
        if path is not self._path:
            self._path = path
            self._path_digest = hashlib.sha256(
                self._encoder.encode(path).encode()
            ).digest()
        record = {k: v for k, v in event.items() if k not in _READERS_FIELDS}
        digest = hashlib.sha256(self._encoder.encode(record).encode())
        if path is not None:
            digest.update(self._path_digest)
        return digest.hexdigest()[:32]


def fingerprint(event: dict) -> str:
    """The fingerprint of a single event."""
    return Fingerprints().of(event)


@dataclass
class Block:
    """A searchable block within a round."""

    round_num: int
    block_num: int
    agent: str
    block_type: str
    content: str
    ts: float = 0.0
    tool_name: str = ""
    channel: str = ""
    block_id: str = ""
    source_ref: str = ""
    source_fingerprint: str = ""


def _content_to_text(content: Any) -> str:
    """Flatten an event's ``content`` to a single searchable string.

    Strings pass through, multimodal parts contribute searchable text or stable
    attachment markers, and dictionaries are handled as single parts.
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        chunks: list[str] = []
        for part in content:
            if isinstance(part, str):
                chunks.append(part)
            elif isinstance(part, dict):
                if isinstance(part.get("text"), str):
                    chunks.append(part["text"])
                elif isinstance(part.get("content"), str):
                    chunks.append(part["content"])
                else:
                    kind = part.get("type") or ""
                    if kind in ("image_url", "image"):
                        chunks.append("[image]")
                    elif kind == "file" and answered_in(part) is None:
                        chunks.append("[file]")
        return " ".join(c for c in chunks if c)
    if isinstance(content, dict):
        return _content_to_text([content])
    return "" if content is None else str(content)


def _tool_result_text(event: dict) -> str:
    """Preserve distinct error and output payloads in one physical result."""
    error = _content_to_text(event.get("error"))
    output = _content_to_text(event.get("output"))
    if not error.strip():
        return output
    if not output.strip() or error == output:
        return error
    return error + "\n" + output


def _event_parts(event: dict) -> tuple[str, list[str], str, str]:
    """``(type, texts, tool name, channel)`` of what one event says."""
    name = str(event.get("name") or "")
    content = _content_to_text(event.get("content", ""))
    match event.get("type", ""):
        case "user_input" | "user_input_injected":
            return "user", [content], "", ""
        case "trigger_fired":
            channel = str(event.get("channel") or "")
            if channel:
                return "channel", [f"[trigger:{channel}] {content}"], "", channel
            return "trigger", [content], "", ""
        case "inbound_message" if event.get("event_type") == EventType.CREATURE_OUTPUT:
            return "channel", [content], "", ""
        case "inbound_message" if event.get("notice"):
            channel = str(event.get("channel") or "")
            return "channel" if channel else "trigger", [content], "", channel
        case "slip" if event.get("source") == JOBS_LOST:
            return "trigger", [str(event.get("slip_text") or "")], "", ""
        case "text" | "text_chunk":
            # Paragraph splits improve retrieval precision for long responses.
            long = len(content) > _PARAGRAPH_CHARS
            texts = content.split("\n\n") if long else [content]
            return "text", [text.strip() for text in texts], "", ""
        case "tool_call":
            args = event.get("args") or {}
            pairs = args.items() if isinstance(args, dict) else [("args", args)]
            shown = " ".join(f"{k}={v}" for k, v in pairs if k != "_tool_call_id")
            text = f"[tool:{name}] {shown}"[:_TOOL_CALL_CHARS]
            return "tool_call", [text], name, ""
        case "tool_result":
            text = _tool_result_text(event)
            if text.strip():
                text = f"[result:{name}] {text}"[:TOOL_RESULT_INDEX_CHARS]
            return "tool_result", [text], name, ""
        case "subagent_call":
            text = f"[subagent:{name}] {_content_to_text(event.get('task'))}"
            return "subagent", [text[:TOOL_RESULT_INDEX_CHARS]], name, ""
        case "subagent_result":
            text = _tool_result_text(event)
            if text.strip():
                text = f"[subagent result:{name}] {text}"[:TOOL_RESULT_INDEX_CHARS]
            return "subagent", [text], name, ""
        case _:
            return "", [], "", ""


def event_blocks(event: dict) -> list[Block]:
    """The searchable blocks of one event, without its place in the history."""
    kind, texts, tool, channel = _event_parts(event)
    if tool in SEARCH_TOOLS and kind in ("tool_call", "tool_result"):
        return []
    return [
        Block(
            round_num=0,
            block_num=0,
            agent="",
            block_type=kind,
            content=text,
            ts=event.get("ts") or 0,
            tool_name=tool,
            channel=channel,
        )
        for text in texts
        if text.strip()
    ]


class BlockReader:
    """Reads consecutive events of one agent into numbered blocks.

    ``cursor`` carries the round and block counters from one run of events to
    the next. A round is the recorded turn, or a running count of the inputs
    where a history has no turn numbers.
    """

    def __init__(self, agent: str, cursor: dict[str, Any]) -> None:
        self._agent = agent
        self._cursor = cursor
        self._fingerprints = Fingerprints()
        self._previous: dict | None = None

    def skip(self, event: dict) -> None:
        """Take an event as already read, so a repeat of it is left out."""
        self._previous = _signature(event)

    def read(self, position: int, event: dict) -> list[Block]:
        """The blocks of the event at ``position`` in the agent's history."""
        signature = _signature(event)
        if signature == self._previous:
            return []
        self._previous = signature
        self._advance_round(event)
        blocks = event_blocks(event)
        source_ref = getattr(event, "source_ref", "")
        source = self._fingerprints.of(event) if source_ref and blocks else ""
        for part, block in enumerate(blocks):
            block.agent = self._agent
            block.round_num = self._cursor["round"]
            block.block_num = self._cursor["block"]
            block.block_id = f"{self._agent}:e{position}:p{part}"
            block.source_ref = source_ref
            block.source_fingerprint = source
            self._cursor["block"] += 1
        return blocks

    def _advance_round(self, event: dict) -> None:
        turn = event.get("turn_index")
        opens = as_shown(event).get("type") in ("user_input", "trigger_fired")
        if type(turn) is int and turn > 0:
            if opens or turn != self._cursor["round"]:
                self._cursor["block"] = 0
            self._cursor["round"] = turn
        elif opens:
            self._cursor["round"] += 1
            self._cursor["block"] = 0


def _signature(event: dict) -> dict:
    return {key: value for key, value in event.items() if key not in _ROW_FIELDS}


def extract_blocks(agent: str, events: Iterable[dict]) -> list[Block]:
    """The numbered blocks of a whole event list."""
    reader = BlockReader(agent, {"round": 0, "block": 0})
    return [
        block
        for position, event in enumerate(events)
        for block in reader.read(position, event)
    ]
