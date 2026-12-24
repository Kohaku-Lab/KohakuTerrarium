"""How services that call themselves OpenAI-compatible really behave, by name.

Each :class:`Manner` refuses what its service refuses, in its words, and sends an answer
in its shape. The sources are the public documents and programs of the services.
"""

import json
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

Body = dict[str, Any]
Refused = tuple[int, Any]
THOUGHT = "I think about it."
_SHORT_ID = re.compile(r"[A-Za-z0-9]{9}")


def _error(status: int, message: str, **more: Any) -> Refused:
    return status, {"error": {"message": message, **more}}


@dataclass(frozen=True)
class Manner:
    """One service: where it lives, what it refuses, how it says an answer.

    ``checks`` look at a chat request; the first that finds fault answers it.
    ``shape`` changes the pieces of an answer, ``too_long`` is its overflow error.
    """

    checks: tuple[Callable[[Body], Refused | None], ...] = ()
    shape: Callable[[list[Body]], list[Body]] = lambda rows: rows
    too_long: Refused = _error(400, "context length exceeded")
    base: str = "/v1"
    nowhere: Any = field(default_factory=lambda: {"detail": "Not Found"})
    row: dict[str, Any] = field(default_factory=dict)
    sees: bool = True
    loads: int = 0

    def refuse(self, body: Body) -> Refused | None:
        return next(filter(None, (check(body) for check in self.checks)), None)


# What services refuse


def _parts(body: Body, kind: str) -> list[int]:
    return [
        at
        for at, message in enumerate(body["messages"])
        if isinstance(message.get("content"), list)
        and any(part.get("type") == kind for part in message["content"])
    ]


def _no_pictures(refused: Refused) -> Callable[[Body], Refused | None]:
    return lambda body: refused if _parts(body, "image_url") else None


def _thinking_comes_back(message: str) -> Callable[[Body], Refused | None]:
    def check(body: Body) -> Refused | None:
        for at, said in enumerate(body["messages"]):
            if said["role"] == "assistant" and not said.get("reasoning_content"):
                return _error(400, message.format(at=at), type="invalid_request_error")
        return None

    return check


def _most_output(body: Body) -> Refused | None:
    if body.get("max_tokens", 0) <= 8192:
        return None
    said = "Invalid max_tokens value, the valid range of max_tokens is [1, 8192]"
    return _error(400, said, type="invalid_request_error")


def _own_temperature(body: Body) -> Refused | None:
    if "temperature" not in body:
        return None
    said = "invalid temperature: only 1 is allowed for this model"
    return _error(400, said, type="invalid_request_error")


def _system_first(body: Body) -> Refused | None:
    if all(m["role"] != "system" for m in body["messages"][1:]):
        return None
    return _error(400, "System message must be at the beginning.")


def _streams_only(body: Body) -> Refused | None:
    if body.get("stream"):
        return None
    said = (
        "This model only support stream mode, please enable the stream parameter to "
        "access the model."
    )
    return _error(400, said, code="invalid_parameter_error")


_MISTRAL_FIELDS = {
    *("model", "messages", "stream", "temperature", "top_p", "max_tokens", "stop"),
    *("tools", "tool_choice", "parallel_tool_calls", "response_format"),
    *("prompt_cache_key", "reasoning_effort", "random_seed", "metadata"),
}
_MISTRAL_MESSAGE = {
    *("role", "content", "tool_calls", "prefix", "tool_call_id", "name"),
}


def _nothing_extra(body: Body) -> Refused | None:
    places = [["body", key] for key in body if key not in _MISTRAL_FIELDS]
    for at, message in enumerate(body["messages"]):
        for key in message.keys() - _MISTRAL_MESSAGE:
            places.append(["body", "messages", at, message["role"], key])
    if not places:
        return None
    said = "Extra inputs are not permitted"
    faults = [{"type": "extra_forbidden", "loc": loc, "msg": said} for loc in places]
    return 422, {"object": "error", "message": {"detail": faults}, "detail": faults}


def _nine_letters(body: Body) -> Refused | None:
    for message in body["messages"]:
        ids = [call["id"] for call in message.get("tool_calls") or []]
        for given in [*ids, *filter(None, [message.get("tool_call_id")])]:
            if not _SHORT_ID.fullmatch(given):
                said = (
                    f"Tool call id was {given} but must be a-z, A-Z, 0-9, with a "
                    "length of 9."
                )
                return 400, {"object": "error", "message": said, "code": "3280"}
    return None


def _answer_after_tools(body: Body) -> Refused | None:
    roles = [message["role"] for message in body["messages"]]
    if ("tool", "user") not in zip(roles, roles[1:]):
        return None
    said = "Unexpected role 'user' after role 'tool'"
    return 400, {"object": "error", "message": said, "code": "3230"}


def _takes_turns(body: Body) -> Refused | None:
    """The check in the chat templates of Gemma and older Mistral models."""
    turns = [
        m["role"]
        for m in body["messages"][body["messages"][0]["role"] == "system" :]
        if m["role"] != "tool" and not m.get("tool_calls")
    ]
    if all(role == ("user", "assistant")[at % 2] for at, role in enumerate(turns)):
        return None
    said = "Conversation roles must alternate user/assistant/user/assistant/..."
    return _error(400, said, type="BadRequestError", param=None, code=400)


def _room_for_both(body: Body) -> Refused | None:
    if body.get("max_tokens", 0) < 32768:
        return None
    wanted = body["max_tokens"]
    said = (
        f"'max_tokens' or 'max_completion_tokens' is too large: {wanted}. This model's "
        "maximum context length is 32768 tokens and your request has 900 input tokens "
        f"({wanted} > 32768 - 900)."
    )
    return _error(400, said, type="BadRequestError", param=None, code=400)


def _one_call_at_once(body: Body) -> Refused | None:
    if all(len(m.get("tool_calls") or []) < 2 for m in body["messages"]):
        return None
    return _error(
        500, "This model only supports single tool-calls at once!", type="server_error"
    )


def _no_system(body: Body) -> Refused | None:
    if all(m["role"] != "system" for m in body["messages"]):
        return None
    said = "Error rendering prompt with jinja template: System role not supported"
    return 400, {"error": said}


def _only_words_in_results(body: Body) -> Refused | None:
    for at in _parts(body, "image_url"):
        if body["messages"][at]["role"] == "tool":
            said = "messages: image_url is only allowed in messages of the role user"
            return 400, {"code": 20015, "message": said, "data": None}
    return None


# How services say an answer


def _with(row: Body, **delta: Any) -> Body:
    choice = {"index": 0, "delta": delta, "finish_reason": None}
    return {**row, "choices": [choice]}


def _calls(rows: list[Body]) -> Iterator[Body]:
    for row in rows:
        yield from row["choices"][0]["delta"].get("tool_calls") or []


def _thinks(name: str) -> Callable[[list[Body]], list[Body]]:
    return lambda rows: [_with(rows[0], **{name: THOUGHT}), *rows]


USAGE = {"prompt_tokens": 40, "completion_tokens": 9, "total_tokens": 49}


def _deepseek(rows: list[Body]) -> list[Body]:
    cached = {"prompt_cache_hit_tokens": 30, "prompt_cache_miss_tokens": 10}
    last = {**rows[-1], "usage": USAGE | cached}
    return _thinks("reasoning_content")([*rows[:-1], last])


def _kimi(rows: list[Body]) -> list[Body]:
    [choice] = rows[-1]["choices"]
    told = {**choice, "usage": USAGE | {"cached_tokens": 30}}
    last = {**rows[-1], "choices": [told]}
    return _thinks("reasoning_content")([*rows[:-1], last])


def _usage_alone(rows: list[Body]) -> list[Body]:
    return [
        *_thinks("reasoning_content")(rows),
        {**rows[0], "choices": [], "usage": USAGE},
    ]


def _in_parts(rows: list[Body]) -> list[Body]:
    """Thinking and text are parts of the content, as Mistral's models send them."""
    thought = {"type": "thinking", "thinking": [{"type": "text", "text": THOUGHT}]}
    said = rows[0]["choices"][0]["delta"].get("content") or ""
    text = [{"type": "text", "text": said}] if said else []
    begun = _with(rows[0], role="assistant", content=[thought])
    last = {**rows[-1], "usage": USAGE}
    return [begun, _with(rows[0], content=text), *rows[1:-1], last]


def _each_alone(rows: list[Body]) -> list[Body]:
    """Every call comes whole and in a piece of its own, all as the first one."""
    calls = list(_calls(rows))
    if not calls:
        return rows
    [ended] = rows[-1]["choices"]
    last = {**rows[-1], "choices": [{**ended, "delta": {}}]}
    alone = [
        _with(rows[0], tool_calls=[{**call, "index": 0, "id": None}]) for call in calls
    ]
    return [*rows[:-1], *alone, last]


def _tagged(rows: list[Body]) -> list[Body]:
    """Thinking stands in the text, its tags cut anywhere."""
    pieces = ["<thi", f"nk>{THOUGHT}</th", "ink>\n\n"]
    return [*(_with(rows[0], content=p) for p in pieces), *_each_alone(rows)]


def _object_arguments(rows: list[Body]) -> list[Body]:
    for call in _calls(rows):
        call["function"]["arguments"] = json.loads(call["function"]["arguments"])
    return _thinks("reasoning_content")(rows)


_VLLM_LONG = (
    "This model's maximum context length is 32768 tokens. However, your prompt contains "
    "at least 32769 input tokens, which exceeds this limit even without any output "
    "tokens. Please reduce the length of the input prompt."
)

MANNERS: dict[str, Manner] = {
    "deepseek": Manner(
        checks=(
            _thinking_comes_back(
                "The `reasoning_content` in the thinking mode must be passed back to "
                "the API."
            ),
            _most_output,
            _no_pictures(
                _error(
                    400,
                    "Failed to deserialize the JSON body into the target type: "
                    "messages[1]: unknown variant `image_url`, expected `text`",
                )
            ),
        ),
        shape=_deepseek,
        too_long=_error(
            400,
            "This model's maximum context length is 32000 tokens. However, you "
            "requested 40000 tokens (39000 in the messages, 1000 in the completion).",
        ),
        sees=False,
    ),
    "kimi": Manner(
        checks=(
            _own_temperature,
            _thinking_comes_back(
                "thinking is enabled but reasoning_content is missing in assistant "
                "tool call message at index {at}"
            ),
        ),
        shape=_kimi,
        too_long=_error(400, "Input token length too long"),
        row={"context_length": 262144, "supports_image_in": True},
    ),
    "qwen": Manner(
        checks=(_system_first, _streams_only),
        shape=_usage_alone,
        too_long=_error(
            400,
            "<400> InternalError.Algo.InvalidParameter: Range of input length should be "
            "[1, 30720]",
            code="invalid_parameter_error",
        ),
        base="/compatible-mode/v1",
    ),
    "glm": Manner(
        shape=_object_arguments,
        too_long=_error(400, "Prompt too long", code="1261"),
        base="/api/paas/v4",
        nowhere={"status": 404, "error": "Not Found", "path": "/v4/v1"},
    ),
    "mistral": Manner(
        checks=(_nothing_extra, _nine_letters, _answer_after_tools),
        shape=_in_parts,
        too_long=(
            400,
            {
                "object": "error",
                "message": "Prompt contains 40000 tokens and 0 draft tokens, too large "
                "for model with 32768 maximum context length",
                "code": "3051",
            },
        ),
        row={"max_context_length": 32768, "capabilities": {"vision": True}},
    ),
    "siliconflow": Manner(
        checks=(_only_words_in_results,),
        shape=_thinks("reasoning_content"),
        too_long=(
            400,
            {
                "code": 20015,
                "message": "length of prompt_tokens (40000) must be less than "
                "max_seq_len (32768).",
                "data": None,
            },
        ),
        nowhere="404 page not found",
    ),
    "vllm": Manner(
        checks=(
            _room_for_both,
            _takes_turns,
            _no_pictures(
                _error(
                    400,
                    "At most 0 image(s) may be provided in one prompt.",
                    type="BadRequestError",
                    code=400,
                )
            ),
        ),
        shape=_thinks("reasoning"),
        too_long=_error(400, _VLLM_LONG, type="BadRequestError", code=400),
        row={"max_model_len": 32768},
        sees=False,
    ),
    "llamacpp": Manner(
        checks=(
            _one_call_at_once,
            _no_pictures(
                _error(
                    500,
                    "image input is not supported - hint: if this is unexpected, you "
                    "may need to provide the mmproj",
                    type="server_error",
                )
            ),
        ),
        too_long=_error(
            400,
            "request (40000 tokens) exceeds the available context size (8192 tokens), "
            "try increasing it",
            type="exceed_context_size_error",
            n_ctx=8192,
        ),
        nowhere={"error": {"message": "File Not Found", "type": "not_found_error"}},
        sees=False,
        loads=2,
    ),
    "ollama": Manner(
        checks=(
            _no_pictures(
                _error(
                    400,
                    '"one-model" does not support vision',
                    type="invalid_request_error",
                )
            ),
        ),
        shape=_thinks("reasoning"),
        too_long=_error(400, "the input length exceeds the context length"),
        nowhere="404 page not found",
        sees=False,
    ),
    "lmstudio": Manner(
        checks=(_no_system,),
        shape=_tagged,
        too_long=(
            400,
            {
                "error": "Trying to keep the first 40000 tokens when context the "
                "overflows. However, the model is loaded with context length of only "
                "4096 tokens, which is not enough."
            },
        ),
        nowhere={"error": "Unexpected endpoint or method. (POST /chat/completions)"},
    ),
}


__all__ = ["MANNERS", "Manner", "Refused", "THOUGHT"]
