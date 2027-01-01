"""One call with everything it was given and everything it gave back."""

import json
import re
from collections.abc import Iterable, Iterator
from contextlib import suppress
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.core.tools.output import cut_noted
from kohakuterrarium.core.tools.whole_output import has_whole, read_whole_from
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.llm.message import content_display_text
from kohakuterrarium.modules.subagent.calls import call_line
from kohakuterrarium.parsing import (
    BRACKET_FORMAT,
    XML_FORMAT,
    ParserConfig,
    ToolCallEvent,
    extract_tool_calls,
    parse_full,
)
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.viewer.subagents import (
    build_subagent_conversation_payload,
)

_CALLS = frozenset({"tool_call", "subagent_call"})
_RESULTS = frozenset({"tool_result", "subagent_result"})
# The name in the tag that opens a call, and the line above a result in a text format.
_TAG = re.compile(r"(?:\[/|<)([\w-]+)")
_ENDED = re.compile(r"^## ([\w-]+)_[0-9a-f]{6,} - [A-Z ]+$", re.M)


def is_inside(which: dict[str, Any]) -> bool:
    """Whether ``which`` names a call inside the sub-agent of a job."""
    return bool(which.get("inside") or which.get("line"))


def build_call_payload(
    store: SessionStore,
    session_name: str,
    *,
    agent: str,
    job_id: str,
    **which: Any,
) -> dict[str, Any]:
    """The call ``job_id`` of ``agent``, or one inside it, from a session file."""
    if not is_inside(which):
        return read_call(store, agent, job_id, **which)
    run = build_subagent_conversation_payload(
        store, session_name, parent=agent, job_id=job_id, name=None, run=None
    )
    return call_inside(run["messages"], **which)


def read_call(
    store: SessionStore, agent: str, job_id: str, *, at: int | None = None, **_: Any
) -> dict[str, Any]:
    """The call ``job_id`` of ``agent`` as the log has it (see :func:`_told`)."""
    seqs = [seq for seq, _, job in store.job_rows(agent) if job == job_id]
    events = store.get_events_at_seqs(agent, seqs)
    rows = [events[seq] for seq in sorted(events)]
    call = _last(rows, _CALLS)
    result = _last(rows, _RESULTS)
    if call is None and result is None:
        raise NotFoundError(f"no record of the call {job_id!r}")
    call, result = call or {}, result or {}
    given = call.get("args")
    if given is None:
        given = {"task": call["task"]} if call.get("task") else {}
    name = str(call.get("name") or result.get("name") or "")
    error = str(result.get("error") or "")
    return _told(name, given, result.get("output"), error, at)


def call_inside(
    messages: list[dict[str, Any]],
    *,
    inside: str = "",
    line: str = "",
    nth: int = 0,
    at: int | None = None,
) -> dict[str, Any]:
    """A call in the conversation of a sub-agent (see :func:`_told`).

    It is known by the id the model gave it (``inside``), else as the ``nth`` one
    that ``line``, the line of its start, tells of.
    """
    calls = [*_native(messages), *_written(messages)]
    if inside:
        found = [call for call in calls if call.id == inside]
    else:
        found = [call for call in calls if line in call.lines][nth : nth + 1]
    if not found:
        raise NotFoundError("the conversation of the sub-agent has no such call")
    [call] = found[:1]
    return _told(call.name, call.args, call.output, "", at)


@dataclass(frozen=True)
class _Call:
    name: str
    args: Any
    output: Any = None
    id: str = ""

    @property
    def lines(self) -> tuple[str, ...]:
        """The line of its start; in earlier versions it told what was typed, too."""
        if not isinstance(self.args, dict):
            return ()
        given = {k: v for k, v in self.args.items() if k != "run_in_background"}
        return call_line(self.name, given), call_line("", given)


def _native(messages: list[dict[str, Any]]) -> Iterator[_Call]:
    """The calls that the service of the model named."""
    answers = {
        message.get("tool_call_id"): message.get("content")
        for message in messages
        if message.get("role") == "tool"
    }
    for message in messages:
        for call in filter(None, message.get("tool_calls") or ()):
            known = call.get("function") or {}
            args = known.get("arguments") or ""
            with suppress(TypeError, ValueError):
                args = json.loads(args)
            at = call.get("id") or ""
            yield _Call(str(known.get("name") or ""), args, answers.get(at), at)


def _written(messages: list[dict[str, Any]]) -> Iterator[_Call]:
    """The calls that stand in the text of an answer, each with its part of the next message."""
    for message, after in zip(messages, [*messages[1:], {}]):
        if message.get("role") != "assistant" or message.get("tool_calls"):
            continue
        text = content_display_text(message.get("content"))
        told = after.get("role") == "user" and content_display_text(after["content"])
        ends = _ENDED.split(told or "")
        results = [*zip(ends[1::2], ends[2::2])]
        for call in _parsed(text):
            own = next((one for one in results if one[0] == call.name), None)
            if own:
                results.remove(own)
            yield _Call(call.name, call.args, own and own[1].strip("\n"))


def _parsed(text: str) -> list[ToolCallEvent]:
    """The calls in ``text``, in the first format that finds one."""
    for form in (BRACKET_FORMAT, XML_FORMAT):
        config = ParserConfig(
            known_tools=set(_TAG.findall(text)), known_subagents=set(), tool_format=form
        )
        if calls := extract_tool_calls(parse_full(text, config)):
            return calls
    return []


def _last(rows: Iterable[dict[str, Any]], kinds: frozenset[str]) -> dict | None:
    found = [row for row in rows if row.get("type") in kinds]
    return found[-1] if found else None


def _told(
    name: str, given: Any, output: Any, error: str, at: int | None
) -> dict[str, Any]:
    """``{name, args, output, error, cut}``; ``output`` is ``None`` before the call ended.

    ``cut`` is there when the tool left something out: ``{left_out, path, here}``, where
    ``here`` says that this computer has the file ``path`` with all of it. With ``at``
    the answer is the piece of that file from the byte ``at`` on.
    """
    noted = cut_noted(content_display_text(output)) if output else None
    if at is not None:
        piece = read_whole_from(noted.path, at) if noted else None
        if piece is None:
            raise NotFoundError("the file with the whole output is not here")
        return piece
    told = {"name": name, "args": given, "output": output, "error": error, "cut": None}
    if noted is not None:
        here = has_whole(noted.path)
        told["cut"] = {"left_out": noted.left_out, "path": noted.path, "here": here}
    return told


__all__ = ["build_call_payload", "call_inside", "is_inside", "read_call"]
