"""Tool calls written as text, for a model whose server takes no tools.

:func:`with_calls_in_text` puts the tools, the calls and their results of a request into
its messages, in the words that most open models are trained on. :class:`TextCalls`
finds the calls in an answer. Everything outside this format sees native calls.
"""

import json
import re
from typing import Any
from uuid import uuid4

_Messages = list[dict[str, Any]]

_OPEN, _CLOSE = "<tool_call>", "</tool_call>"
_HOW = """# Tools

You may call one or more functions to assist with the user query.

You are provided with function signatures within <tools></tools> XML tags:
<tools>
{tools}
</tools>

For each function call, return a json object with function name and arguments within \
<tool_call></tool_call> XML tags:
<tool_call>
{{"name": <function-name>, "arguments": <args-json-object>}}
</tool_call>

Answer in plain words when that is enough. When you need to {uses} these functions are \
for, answer with the call alone: it is run at once, and its result is the next message. \
Never make up a result."""
# What a small model says it cannot do unless it is told.
_USES = {"read": "read a file", "bash": "run a command"}
_RESULT = "<tool_response>\n{}\n</tool_response>"
_NAME = re.compile(r'"name"\s*:\s*"([^"\\]+)"')
_ARGUMENTS = re.compile(r'"(?:arguments|parameters)"\s*:\s*')
# How Qwen3-Coder and some others write a call between the same tags.
_TAGGED = re.compile(r"<function=([^>\s]+)>(.*?)(?:</function>|\Z)", re.DOTALL)
_PARAMETER = re.compile(
    r"<parameter=([^>\s]+)>\n?(.*?)\n?(?:</parameter>|(?=<parameter=)|\Z)", re.DOTALL
)
_FENCE = re.compile(r"\s*```[a-z_]*\s*\n")
# A code block that many small models put around their calls, up to the first call.
_OPENED_FENCE = re.compile(r"(?:```[a-z_]*\s*|`{1,2})\Z")
_FENCE_MARK = "```"
_BARE = '{"name":"'
# Braces that a small model forgets at the end.
_FORGOTTEN = ("", "}", "}}")


def with_calls_in_text(messages: _Messages, tools: list[dict[str, Any]]) -> _Messages:
    """``messages`` with ``tools``, calls and results as text; the given ones stay."""
    if not tools and not any(_about_a_call(message) for message in messages):
        return messages
    listed = "\n".join(json.dumps(tool, ensure_ascii=False) for tool in tools)
    told = _HOW.format(tools=listed, uses=_uses(tools))
    changed: _Messages = []
    for message in messages:
        role = message.get("role")
        if calls := message.get("tool_calls"):
            message = {k: v for k, v in message.items() if k != "tool_calls"}
            said = [message.get("content") or "", *map(_written, calls)]
            message["content"] = "\n".join(part for part in said if part)
        elif role == "tool":
            result = {"role": "user", "content": _as_result(message.get("content"))}
            if changed and changed[-1].get("_results"):
                changed[-1]["content"] = _behind(changed[-1], result)
                continue
            message = {**result, "_results": True}
        changed.append(message)
    changed = [{k: v for k, v in m.items() if k != "_results"} for m in changed]
    if not tools:
        return changed
    if changed and changed[0].get("role") == "system":
        first = {"role": "system", "content": f"\n\n{told}"}
        changed[0] = {**changed[0], "content": _behind(changed[0], first, "")}
        return changed
    return [{"role": "system", "content": told}, *changed]


def _uses(tools: list[dict[str, Any]]) -> str:
    names = {(tool.get("function") or {}).get("name") for tool in tools}
    known = [use for name, use in _USES.items() if name in names]
    return " or ".join([*known, "do anything else" if known else "do anything"])


def _about_a_call(message: dict[str, Any]) -> bool:
    return bool(message.get("tool_calls")) or message.get("role") == "tool"


def _written(call: dict[str, Any]) -> str:
    function = call.get("function") or {}
    given = function.get("arguments") or "{}"
    arguments = given if isinstance(given, str) else json.dumps(given)
    name = json.dumps(function.get("name") or "")
    return f'{_OPEN}\n{{"name": {name}, "arguments": {arguments}}}\n{_CLOSE}'


def _as_result(content: Any) -> Any:
    if not isinstance(content, list):
        return _RESULT.format(content or "")
    begin, end = _RESULT.split("{}")
    text = [{"type": "text", "text": begin}, *content, {"type": "text", "text": end}]
    return text


def _behind(first: dict[str, Any], then: dict[str, Any], gap: str = "\n") -> Any:
    """The contents of two messages as one."""
    one, two = first.get("content") or "", then.get("content") or ""
    if isinstance(one, str) and isinstance(two, str):
        return f"{one}{gap}{two}"
    parts = [
        [{"type": "text", "text": side}] if isinstance(side, str) else side
        for side in (one, two)
    ]
    return [part for side in parts for part in side]


class TextCalls:
    """Takes the calls out of the text of one answer, piece by piece.

    ``tools`` are those of the request. With ``bare`` an answer that is nothing but the
    JSON of a call counts as one too, as models without a format of their own write it.
    """

    def __init__(self, tools: list[dict[str, Any]], *, bare: bool = False) -> None:
        self._tools = {
            function["name"]: function.get("parameters") or {}
            for function in (tool.get("function") or {} for tool in tools)
            if function.get("name")
        }
        self._any_name = bare
        self._state = "begin" if bare else "text"
        self._held = ""
        self._name = ""
        # The code block that was opened around the calls, not shown.
        self._fence = ""
        # How many fences the text shown so far has: an odd one is still open.
        self._fences = 0
        self.calls: list[dict[str, str]] = []

    def feed(self, text: str) -> str:
        """What of the answer can be shown after ``text`` came."""
        self._held += text
        if self._state == "begin":
            if self._may_be_bare():
                return ""
            self._state = "text"
        shown = ""
        while True:
            if self._state == "call":
                body, closed, after = self._held.partition(_CLOSE)
                if not closed:
                    return shown
                self._state, self._name, self._held = "text", "", after
                shown += self._take(body, f"{_OPEN}{body}{_CLOSE}")
                continue
            if self._fence and not self._past_fence():
                return shown
            before, opened, after = self._held.partition(_OPEN)
            if not opened:
                kept = _begun(before)
                self._held = before[len(before) - kept :]
                seen = before[: len(before) - kept]
                self._fences += seen.count(_FENCE_MARK)
                return shown + seen
            shown += self._without_fence(before)
            self._state, self._held = "call", after

    def rest(self) -> str:
        """What is left at the end; a call that was not closed counts as one."""
        held, self._held = self._held, ""
        match self._state:
            case "call":
                return self._take(held, f"{_OPEN}{held}")
            case "begin":
                body = _FENCE.sub("", held, count=1).strip().removesuffix("```")
                return self._take(body, held)
        return "" if self._fence and _FENCE_MARK.startswith(held.strip()) else held

    @property
    def writing(self) -> str:
        """The name of the call that is being written, once it is there."""
        if self._state == "text":
            return ""
        if not self._name and (found := _NAME.search(self._held)):
            self._name = found[1]
        return self._name

    @property
    def size(self) -> int:
        """The characters of that call so far."""
        return len(self._held)

    def written(self) -> str:
        """The arguments of that call so far."""
        found = _ARGUMENTS.search(self._held)
        return self._held[found.end() :] if found else ""

    def _past_fence(self) -> bool:
        """Leave out the end of the code block around the calls, once it is there."""
        text = self._held.lstrip()
        if text.startswith(_FENCE_MARK):
            self._fence, self._held = "", text.removeprefix(_FENCE_MARK)
        elif _FENCE_MARK.startswith(text) or _OPEN.startswith(text):
            return False
        elif text.startswith(_OPEN):
            self._held = text
        else:
            self._fence = ""
        return True

    def _without_fence(self, before: str) -> str:
        """``before`` a call, without a code block that begins at its end."""
        found = _OPENED_FENCE.search(before)
        is_open = (self._fences + before.count(_FENCE_MARK)) % 2
        if found and found[0].startswith(_FENCE_MARK) and is_open:
            before, self._fence = before[: found.start()], found[0]
        self._fences += before.count(_FENCE_MARK)
        return before

    def _may_be_bare(self) -> bool:
        text = self._held.lstrip()
        if text.startswith("```"[: len(text)]):
            if not (fence := _FENCE.match(self._held)):
                return len(text) < 20 and "\n" not in text
            text = self._held[fence.end() :].lstrip()
        begun = "".join(text[: 4 * len(_BARE)].split())
        return _BARE.startswith(begun[: len(_BARE)])

    def _take(self, body: str, whole: str) -> str:
        """Keep the calls in ``body``; ``whole`` again when there is none."""
        # Without tags only a tool of the request tells a call from other JSON.
        known = self._state == "begin" or not self._any_name
        found = [one for one in self._read(body) if not known or one[0] in self._tools]
        for name, arguments in found:
            call_id = f"call_{uuid4().hex[:12]}"
            self.calls.append({"id": call_id, "name": name, "arguments": arguments})
        if found:
            return ""
        fence, self._fence = self._fence, ""
        return fence + whole

    def _read(self, body: str) -> list[tuple[str, str]]:
        for end in _FORGOTTEN:
            try:
                read = json.loads(body.strip() + end, strict=False)
            except ValueError:
                continue
            rows = read if isinstance(read, list) else [read]
            return [call for row in rows if (call := _call_of(row))]
        if tagged := _TAGGED.findall(body):
            return [(name, self._typed(name, given)) for name, given in tagged]
        # Its arguments are no JSON; whoever runs the call says so to the model.
        if named := _NAME.search(body):
            begin = _ARGUMENTS.search(body)
            return [(named[1], body[begin.end() :].strip() if begin else "{}")]
        return []

    def _typed(self, name: str, given: str) -> str:
        """Tagged parameters as JSON, each of the type that the tool wants."""
        wanted = self._tools.get(name, {}).get("properties") or {}
        arguments: dict[str, Any] = {}
        for key, value in _PARAMETER.findall(given):
            arguments[key] = value
            if (wanted.get(key) or {}).get("type", "string") != "string":
                try:
                    arguments[key] = json.loads(value)
                except ValueError:
                    continue
        return json.dumps(arguments, ensure_ascii=False)


def _call_of(row: Any) -> tuple[str, str] | None:
    if not isinstance(row, dict):
        return None
    inner = row.get("function")
    row = inner if isinstance(inner, dict) else row
    name = row.get("name")
    if not isinstance(name, str) or not name:
        return None
    given = row.get("arguments", row.get("parameters", {}))
    if isinstance(given, str):
        return name, given or "{}"
    return name, json.dumps(given or {}, ensure_ascii=False)


def _begun(text: str) -> int:
    """How many characters at the end of ``text`` may begin a call."""
    sizes = range(min(len(_OPEN) - 1, len(text)), 0, -1)
    size = next((n for n in sizes if text.endswith(_OPEN[:n])), 0)
    fence = _OPENED_FENCE.search(text[: len(text) - size])
    return size + (len(fence[0]) if fence else 0)


__all__ = ["TextCalls", "with_calls_in_text"]
