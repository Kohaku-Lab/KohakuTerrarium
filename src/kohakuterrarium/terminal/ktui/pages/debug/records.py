"""What the Debug page lists: log lines, session events, tool calls and the parts of the
system prompt, all as :class:`Record`.
"""

import json
import re
import time
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from typing import Any

from kohakuterrarium.session.given import WRITTEN_BY
from kohakuterrarium.terminal.ktui.format import args_preview, one_line, tokens
from kohakuterrarium.terminal.ktui.frame.look import colourless
from kohakuterrarium.terminal.ktui.words import many, say
from kohakuterrarium.utils.steps.typed import line_without_typed

# events that say little alone: consecutive ones are one row
SMALL = {
    "plugin_hook_timing": ("{n} plugin timing", "{n} plugin timings"),
    "text_chunk": ("{n} piece of text", "{n} pieces of text"),
    "user_input": ("{n} input", "{n} inputs"),
    "assistant_round_start": ("{n} round start", "{n} round starts"),
    "processing_start": ("{n} turn start", "{n} turn starts"),
    "processing_end": ("{n} turn end", "{n} turn ends"),
    "cache_stats": ("{n} cache figure", "{n} cache figures"),
    "turn_token_usage": ("{n} turn figure", "{n} turn figures"),
    "subagent_token_usage": ("{n} sub-agent figure", "{n} sub-agent figures"),
}
# not worth a line beside what a record says
INNER = {
    "type",
    "ts",
    "event_id",
    "session_id",
    "branch_id",
    "parent_branch_path",
    "spawned_in_turn",
}
# fields long enough to be the body of a record
BODIES = ("content", "output", "result", "error", "text", "detail", "summary")
TONES = {"E": "error", "C": "error", "W": "warn"}
LEVELS = {"D": "debug", "I": "info", "W": "warning", "E": "error", "C": "critical"}
LOG_LINE = re.compile(r"(\d\d:\d\d:\d\d) ([DIWEC]) ([^:\s]+): (.*)", re.S)
SERVER_LINE = re.compile(r"\[(\d\d:\d\d:\d\d)\] \[([^\]]+)\] \[([A-Z]+)\] (.*)", re.S)
HEADING = re.compile(r"^#{1,2} +(.+)$")
SEVERAL = ("{n} small record", "{n} small records")
TEXT_MAX = 200


@dataclass(frozen=True)
class Record:
    """One row, and what is beside it: ``fields`` (name, value), then ``body``. ``raw`` is what
    it was read from."""

    id: str
    time: str = ""
    kind: str = ""
    text: str = ""
    tone: str | None = None
    icon: str = " "
    fields: tuple[tuple[str, str], ...] = ()
    body: str = ""
    raw: Any = field(default=None, compare=False)

    @property
    def title(self) -> str:
        return "  ".join(p for p in (self.kind or self.text, self.time) if p)

    @property
    def words(self) -> str:
        """All that finds it: what is shown of it, whole, and what it was read from."""
        told = [f"{name} {value}" for name, value in self.fields]
        raw = self.raw if isinstance(self.raw, str) else self.as_json()
        return "\n".join((self.text, *told, self.body, raw))

    def as_json(self) -> str:
        return json.dumps(self.raw, ensure_ascii=False, indent=2, default=str)


# -- session events ------------------------------------------------------


def stamp(event: dict) -> str:
    ts = event.get("ts") or event.get("timestamp")
    if isinstance(ts, (int, float)):
        return time.strftime("%H:%M:%S", time.localtime(ts))
    return str(ts or "")[11:19]


def event_records(events: Iterable[dict]) -> list[Record]:
    """The events in order: a call with its result in one record, small ones folded."""
    out: list[Record] = []
    calls: dict[str, int] = {}
    small: list[dict] = []
    for event in events:
        kind = str(event.get("type") or "?")
        if kind in SMALL:
            small.append(event)
            continue
        call, ends = _call_of(kind, event)
        if ends and call in calls:
            at = calls.pop(call)
            made = _call if kind == "tool_result" else _inner_call
            out[at] = made(out[at].raw, event)
            continue
        if small:
            out.append(_folded(small))
            small = []
        if call and not ends:
            calls[call] = len(out)
        out.append(_event(kind, event))
    if small:
        out.append(_folded(small))
    return _told_apart(out)


def _call_of(kind: str, event: dict) -> tuple[str, bool]:
    """Which call the event belongs to (none: empty), and whether it ends it."""
    if kind in ("tool_call", "tool_result"):
        return str(event.get("call_id") or ""), kind == "tool_result"
    if kind == "subagent_tool":
        call = f"{event.get('job_id')}/{event.get('tool_name')}"
        return call, event.get("activity") != "tool_start"
    return "", False


def _told_apart(records: list[Record]) -> list[Record]:
    """Each with an id of its own (events of an old session may lack theirs)."""
    seen: Counter[str] = Counter()
    out = []
    for r in records:
        seen[r.id] += 1
        n = seen[r.id]
        out.append(r if n == 1 else replace(r, id=f"{r.id}:{n}"))
    return out


def call_records(events: Iterable[dict]) -> list[Record]:
    """Only the tool calls."""
    wanted = ("tool_call", "tool_result")
    return event_records(e for e in events if e.get("type") in wanted)


def _id(event: dict) -> str:
    return f"event:{event.get('event_id') or event.get('ts')}"


def _each_hook(event: dict) -> list[dict]:
    """The event itself, or of the summed timings of a turn one for every hook."""
    hooks = event.get("hooks")
    if event.get("type") != "plugin_hook_timing" or not isinstance(hooks, list):
        return [event]
    same = {k: event[k] for k in ("type", "ts") if k in event}
    return [{**same, **hook} for hook in hooks if isinstance(hook, dict)]


def _folded(events: list[dict]) -> Record:
    kinds = {SMALL[str(e.get("type"))] for e in events}
    one, more = kinds.pop() if len(kinds) == 1 else SEVERAL
    rows = [row for e in events for row in _each_hook(e)]
    lines = [f"{stamp(e)}  {e.get('type'):<22} {_rest(e)}" for e in rows]
    return Record(
        id=_id(events[0]),
        time=stamp(events[0]),
        text=many(len(rows), one, more),
        tone="faint",
        body="\n".join(lines),
        raw=events,
    )


def _rest(event: dict) -> str:
    shown = {k: v for k, v in event.items() if _told(k) and "turn" not in k}
    return one_line(" ".join(f"{k}={v}" for k, v in shown.items()), TEXT_MAX)


def _event(kind: str, event: dict) -> Record:
    get = event.get
    made = Record(id=_id(event), time=stamp(event), raw=event)
    match kind:
        case "user_message":
            text = _text(get("content"))
            who = get(WRITTEN_BY) or say("you")
            return replace(made, kind=who, text=_short(text), body=text)
        case "assistant_message":
            message = get("message") if isinstance(get("message"), dict) else {}
            text = _text(message.get("content"))
            return replace(made, kind=say("reply"), text=_short(text), body=text)
        case "tool_call":
            return _call(event, None)
        case "tool_result":
            return _call({**event, "args": {}}, event)
        case "token_usage":
            total, cached = get("prompt_tokens") or 0, get("cached_tokens") or 0
            said = (
                say("in {prompt} ({pct}% cached) · out {out}")
                if total
                else say("in {prompt} · out {out}")
            )
            text = say(
                said,
                prompt=tokens(total),
                pct=cached * 100 // total if total else 0,
                out=tokens(get("completion_tokens") or 0),
            )
            return replace(made, kind=say("tokens"), text=text, fields=_fields(event))
        case "subagent_call":
            task = str(get("task") or "")
            text = f"{get('name')}  {_short(task)}"
            shown = _fields(event, ("task",))
            return replace(made, kind=say("agent"), text=text, body=task, fields=shown)
        case "subagent_tool":
            return _inner_call(event, None)
        case "subagent_result":
            bad = get("error")
            said = _said(event, "error" if bad else "output")
            return replace(
                made,
                kind=say("agent"),
                text=f"{get('name')}  {_short(said['body'])}",
                icon="✗" if bad else "✓",
                tone="error" if bad else None,
                **said,
            )
    body = next((k for k in BODIES if get(k)), "")
    said = _said(event, body)
    text = _short(said["body"]) or _short(get("name") or get("label") or "")
    bad = "error" in kind or bool(get("error"))
    name = kind.removeprefix("activity:").replace("_", " ")
    return replace(
        made,
        kind="·",
        text=f"{name}  {text}",
        icon="✗" if bad and colourless() else " ",
        tone="error" if bad else None,
        **said,
    )


def _call(call: dict, result: dict | None) -> Record:
    """A tool call, with its result once there is one."""
    name, args = str(call.get("name") or "?"), call.get("args") or {}
    made = Record(
        id=_id(call),
        time=stamp(call),
        kind=say("tool"),
        text=f"{name}  {args_preview(name, args, TEXT_MAX)}".rstrip(),
        raw=call,
    )
    shown = [(say("tool"), name)]
    if isinstance(args, dict):
        shown += [(str(k), _text(v)) for k, v in args.items()]
    if result is None:
        return replace(made, fields=tuple(shown))
    error = result.get("error")
    took = (result.get("ts") or 0) - (call.get("ts") or 0)
    if took > 0:
        shown.append((say("took"), f"{took:.1f} s"))
    if error:
        shown.append((say("error"), _text(error)))
    if result.get("exit_code") is not None:
        shown.append((say("exit code"), str(result["exit_code"])))
    return replace(
        made,
        icon="✗" if error else "✓",
        tone="error" if error else None,
        fields=tuple(shown),
        body=_text(result.get("output")),
        raw=[call, result] if result is not call else result,
    )


def _inner_call(call: dict, result: dict | None) -> Record:
    """A tool call of a sub-agent, with what it returned once it did."""
    last = result or call
    tool = call.get("tool_name")
    text = f"{call.get('subagent')} · {tool}  "
    made = Record(
        id=_id(call),
        time=stamp(call),
        kind=say("agent"),
        text=text + _short(line_without_typed(tool, call.get("detail"))),
        raw=call if result is None else [call, result],
        **_said(last, "detail"),
    )
    if result is None:
        return made
    asked = ((say("asked"), _text(call.get("detail"))), *made.fields)
    failed = result.get("activity") == "tool_error"
    tone = "error" if failed else None
    return replace(made, fields=asked, icon="✗" if failed else "✓", tone=tone)


def _said(event: dict, body: str) -> dict[str, Any]:
    return {"body": _text(event.get(body)), "fields": _fields(event, (body,))}


def _told(key: str) -> bool:
    return key not in INNER and not key.startswith("_")


def _fields(event: dict, without: tuple[str, ...] = ()) -> tuple[tuple[str, str], ...]:
    return tuple(
        (key.replace("_", " "), _text(value))
        for key, value in event.items()
        if _told(key) and key not in without and value not in (None, "")
    )


def _text(value: Any) -> str:
    """A message's content as text: its text parts, and the others by their type."""
    if isinstance(value, str):
        return value
    if value is None:
        return ""
    if isinstance(value, list) and all(isinstance(p, dict) for p in value):
        parts = [p.get("text") or f"[{p.get('type', '?')}]" for p in value]
        return "\n".join(map(str, parts))
    return json.dumps(value, ensure_ascii=False, default=str)


def _short(text: Any) -> str:
    return one_line(str(text or ""), TEXT_MAX)


# -- logs ----------------------------------------------------------------


def log_records(lines: list[str], first: int, source: str = "log") -> list[Record]:
    """Log lines, the ones that go on with a record (a traceback) in it. ``first`` is the number
    of the first line, so a record keeps its id while older ones go."""
    out: list[Record] = []
    for number, line in enumerate(lines, first):
        found = LOG_LINE.fullmatch(line) or SERVER_LINE.fullmatch(line)
        if found is None and out and not line.startswith("["):
            whole = f"{out[-1].raw}\n{line}"
            out[-1] = replace(out[-1], body=whole, raw=whole)
            continue
        out.append(_log_line(f"{source}:{number}", line, found))
    return out


def _log_line(record_id: str, line: str, found: re.Match | None) -> Record:
    if found is None:
        stray = line.startswith("[err]")
        return Record(
            id=record_id, text=line, body=line, raw=line, tone="warn" if stray else None
        )
    at, second, third, text = found.groups()
    level, module = (second, third) if len(second) == 1 else (third[0], second)
    return Record(
        id=record_id,
        time=at,
        kind="" if level == "I" else say(LEVELS.get(level, level)),
        text=f"{module.rpartition('.')[2]}: {text}",
        tone=TONES.get(level),
        fields=(
            (say("level"), say(LEVELS.get(level, level))),
            (say("from"), module),
        ),
        body=text,
        raw=line,
    )


# -- the system prompt ---------------------------------------------------


def prompt_records(prompt: str) -> list[Record]:
    """The prompt's parts by heading; a ``#`` line in a code block starts none."""
    parts: list[tuple[str, list[str]]] = [(say("before the first heading"), [])]
    fenced = False
    for line in prompt.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        found = None if fenced else HEADING.match(line)
        if found is not None:
            parts.append((found[1].strip(), []))
        parts[-1][1].append(line)
    out = [Record("part:all", text=say("the whole prompt"), body=prompt, raw=prompt)]
    for i, (title, lines) in enumerate(parts):
        body = "\n".join(lines).strip()
        if body:
            out.append(Record(f"part:{i}", text=title, body=body, raw=body))
    return out
