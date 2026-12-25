"""One-line descriptions of recorded tool calls, results and sub-agent runs."""

import json

from kohakuterrarium.session.search.blocks import _content_to_text, _tool_result_text
from kohakuterrarium.session.store.events.tally import event_failed

LINE_CHARS = 160
_ARGUMENT_CHARS = 100
_OUTPUT_CHARS = 100
# Arguments that say what a call is about, most telling first.
_KEY_ARGUMENTS = (
    "command",
    "code",
    "pattern",
    "query",
    "url",
    "path",
    "file_path",
    "task",
    "prompt",
    "message",
    "name",
)
CALL_TYPES = ("tool_call", "subagent_call")
RESULT_TYPES = ("tool_result", "subagent_result")


def one_line(text: str, limit: int = LINE_CHARS) -> str:
    """``text`` on one line, cut to ``limit`` characters."""
    # Only the beginning is shown, so only that much is normalized.
    line = " ".join(text[: limit * 8].split())
    return line if len(line) <= limit else line[: limit - 1] + "…"


def excerpt(text: str, position: int, limit: int) -> str:
    """About ``limit`` characters around ``position``, on one line."""
    start = max(0, position - limit // 4)
    if len(text) <= limit:
        start = 0
    shown = " ".join(text[start : start + limit].split())
    head = "…" if start else ""
    tail = "…" if start + limit < len(text) else ""
    return f"{head}{shown}{tail}"


def _key_argument(event: dict) -> str:
    """The argument that best tells what a call did."""
    if event.get("type") == "subagent_call":
        return one_line(_content_to_text(event.get("task")), _ARGUMENT_CHARS)
    args = event.get("args")
    if not isinstance(args, dict):
        return one_line(str(args or ""), _ARGUMENT_CHARS)
    shown = {k: v for k, v in args.items() if not str(k).startswith("_") and v}
    for key in _KEY_ARGUMENTS:
        if isinstance(shown.get(key), str):
            return one_line(shown[key], _ARGUMENT_CHARS)
    for value in shown.values():
        if isinstance(value, str):
            return one_line(value, _ARGUMENT_CHARS)
    if not shown:
        return ""
    return one_line(json.dumps(shown, ensure_ascii=False, default=str), _ARGUMENT_CHARS)


def _status(event: dict) -> str:
    if event.get("cancelled") or event.get("interrupted"):
        return "stopped"
    code = event.get("exit_code")
    if event_failed(event):
        return f"error (exit {code})" if code not in (None, 0) else "error"
    return "ok"


def describe(event: dict, call: dict | None = None) -> str:
    """One line for a tool or sub-agent event: name, main argument, outcome, size.

    ``call`` is the recorded call a result belongs to. Any other event gives
    an empty string.
    """
    kind = event.get("type")
    if kind not in CALL_TYPES and kind not in RESULT_TYPES:
        return ""
    name = str(event.get("name") or "?")
    argument = _key_argument(event if kind in CALL_TYPES else call or {})
    line = f"{name}: {argument}" if argument else name
    if kind in CALL_TYPES:
        return line
    output = _tool_result_text(event)
    line += f" -> {_status(event)}, {len(output):,} chars"
    shown = one_line(output, _OUTPUT_CHARS)
    return f"{line}: {shown}" if shown else line
