"""How a service wants its Chat Completions requests, learnt from what it refuses.

Services that call themselves OpenAI-compatible differ in fields, limits and the order
of messages. A :class:`Manners` belongs to one model at one address. It learns from the
words of a refusal and shapes every later request of this process.
"""

import re
from collections.abc import Callable
from typing import Any

from kohakuterrarium.llm.openai import reshape
from kohakuterrarium.llm.openai.text_calls import with_calls_in_text
from kohakuterrarium.llm.recovery.errors import complaint_of, told_room
from kohakuterrarium.llm.recovery.refusal import NO_TOOLS

# It takes no tools: they are told, called and answered in the text.
CALLS_IN_TEXT = "calls_in_text"

# Fields that KT adds and a request can do without.
_OPTIONAL = ("prompt_cache_key", "stream_options", "temperature")
_NOT_TAKEN = (
    "extra inputs",
    "extra_forbidden",
    "extra fields",
    "additional properties",
    "unsupported",
    "not supported",
    "not support",
    "unknown",
    "unrecognized",
    "unexpected",
    "not permitted",
    "not allowed",
    "is allowed",
    "only the default",
)
_CAPS = (
    re.compile(r"\[\s*\d+\s*,\s*(\d+)\s*\]"),
    re.compile(
        r"(?:at most|less than or equal to|<=|no more than|not exceed|maximum(?: \w+)* is)"
        r"\D{0,12}(\d+)"
    ),
)
_BAD_VALUE = ("invalid", "illegal", "非法", "不合法", "too large")
_STREAM_ONLY = re.compile(
    r"only supports? stream|enable the stream|non-?streaming calls?"
)
_SAYS = {
    "short_ids": re.compile(r"tool call ids?\b.*\blength (?:of )?9\b", re.DOTALL),
    "one_call_each": re.compile(r"single tool[- ]calls? at once"),
    "answered_tools": re.compile(r"unexpected role '?user'? after role '?tool"),
    "alternate": re.compile(r"roles must alternate"),
    "no_system": re.compile(r"system role (?:is )?not supported"),
    "system_first": re.compile(
        r"system messages? (?:must|should|can only) be (?:at the beginning|(?:the )?first)"
    ),
    "all_reasoning": re.compile(
        r"reasoning_content\b.*(?:must be passed back|is missing)", re.DOTALL
    ),
}
# In the order in which they are made.
_CHANGES: tuple[tuple[str, Callable[[list[dict]], list[dict]]], ...] = (
    ("images_apart", reshape.move_tool_result_images),
    ("no_reasoning", reshape.without_reasoning),
    ("all_reasoning", reshape.with_all_reasoning),
    ("one_call_each", reshape.one_call_each),
    ("short_ids", reshape.with_short_ids),
    ("no_system", reshape.system_into_user),
    ("system_first", reshape.one_system_message),
    ("answered_tools", reshape.answer_after_tools),
    ("alternate", reshape.alternating),
)
# Refusals of the request itself; a chat template that fails is a 500 of its server.
_REFUSED = (400, 404, 422, 500, 501)


class Manners:
    """What one model at one address takes."""

    def __init__(self) -> None:
        self.traits: set[str] = set()
        self.left_out: set[str] = set()
        self.most_output: int | None = None

    @property
    def stream_only(self) -> bool:
        """Whether it answers only in pieces."""
        return "stream_only" in self.traits

    @property
    def known(self) -> tuple[int, int, int | None]:
        """How much is known; it changes with everything that another request learns."""
        return len(self.traits), len(self.left_out), self.most_output

    def shaped(self, request: dict[str, Any]) -> dict[str, Any]:
        """``request`` as this service takes it; the given one stays as it is."""
        if not (self.traits or self.left_out or self.most_output):
            return request
        shaped = {k: v for k, v in request.items() if k not in self.left_out}
        if self.most_output and shaped.get("max_tokens"):
            shaped["max_tokens"] = min(shaped["max_tokens"], self.most_output)
        if "completion_tokens" in self.traits and "max_tokens" in shaped:
            limit = shaped.pop("max_tokens")
            shaped["max_completion_tokens"] = limit
        if CALLS_IN_TEXT in self.traits:
            tools = shaped.pop("tools", None) or []
            shaped["messages"] = with_calls_in_text(shaped["messages"], tools)
        for trait, change in _CHANGES:
            if trait in self.traits:
                shaped["messages"] = change(shaped["messages"])
        return shaped

    def learn(self, exc: BaseException, request: dict[str, Any]) -> list[str]:
        """What the refusal of ``request`` taught."""
        if getattr(exc, "status_code", None) not in _REFUSED:
            return []
        said = complaint_of(exc).lower()
        learnt = self._output(said, request)
        if not learnt:
            learnt = self._fields(said, request)
        return [*learnt, *self._messages(said, request)]

    def _fields(self, said: str, request: dict[str, Any]) -> list[str]:
        if not _has(said, _NOT_TAKEN):
            return []
        named = {
            name
            for name in _OPTIONAL
            if name in request and re.search(rf"\b{name}\b", said)
        } - self.left_out
        self.left_out |= named
        return sorted(named)

    def _output(self, said: str, request: dict[str, Any]) -> list[str]:
        wanted = request.get("max_tokens")
        if not wanted or "max_tokens" in self.left_out:
            return []
        limit, used = told_room(said)
        if limit and used is not None and used < limit:
            self.left_out.add("max_tokens")
            return ["max_tokens"]
        if not re.search(r"max_(?:completion_|output_)?tokens|completion tokens", said):
            return []
        for pattern in _CAPS:
            found = pattern.search(said)
            if found and 0 < int(found[1]) < min(wanted, self.most_output or wanted):
                self.most_output = int(found[1])
                return ["max_tokens"]
        renamed = "max_completion_tokens" in said and _has(said, _NOT_TAKEN)
        if renamed and "completion_tokens" not in self.traits:
            self.traits.add("completion_tokens")
            return ["max_completion_tokens"]
        if _has(said, _BAD_VALUE) or _has(said, _NOT_TAKEN):
            self.left_out.add("max_tokens")
            return ["max_tokens"]
        return []

    def _messages(self, said: str, request: dict[str, Any]) -> list[str]:
        messages = request["messages"]
        found = {trait for trait, says in _SAYS.items() if says.search(said)}
        if (
            "all_reasoning" not in found
            and re.search(r"\breasoning(?:_content|_details)?\b|thinking chunk", said)
            and _has(said, _NOT_TAKEN)
            and reshape.has_reasoning(messages)
        ):
            found.add("no_reasoning")
        if (
            "image" in said
            and ("tool" in said or _has(said, _NOT_TAKEN))
            and reshape.has_tool_images(messages)
        ):
            found.add("images_apart")
        if not request.get("stream") and _STREAM_ONLY.search(said):
            found.add("stream_only")
        if request.get("tools") and _has(said, NO_TOOLS):
            found.add(CALLS_IN_TEXT)
        found -= self.traits
        self.traits |= found
        return sorted(found)


_KNOWN: dict[tuple[str, str], Manners] = {}


def manners_of(base_url: str, model: str) -> Manners:
    """The manners of ``model`` at ``base_url``, shared by everybody who asks it."""
    return _KNOWN.setdefault((base_url.rstrip("/"), model), Manners())


def _has(said: str, words: tuple[str, ...]) -> bool:
    return any(word in said for word in words)


__all__ = ["CALLS_IN_TEXT", "Manners", "manners_of"]
