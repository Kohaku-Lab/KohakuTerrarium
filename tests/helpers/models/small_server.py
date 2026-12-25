"""Local model servers with little context: Ollama, llama.cpp, LM Studio and vLLM.

Each counts the tokens of a request and treats one that is too long as its program does:
Ollama leaves out old messages without a word, the others refuse in their own words. What
the model reads after that is in :attr:`SmallServer.seen`.
"""

import base64
import io
import json
import threading
import wave
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler
from typing import Any

import pytest

from tests.helpers.models.fake_model_server import Answer, short_answer
from tests.helpers.network.local_http import LocalHTTPServer

Body = dict[str, Any]
KINDS = ("ollama", "llamacpp", "lmstudio", "vllm")


def tokens_of(value: Any) -> int:
    """About four letters to a token, one token to a character that is not ASCII."""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    wide = sum(not char.isascii() for char in text)
    return (len(text) - wide) // 4 + wide


def _words(message: Body) -> str:
    content = message.get("content") or ""
    if isinstance(content, str):
        return content
    return " ".join(part.get("text", "") for part in content)


def _seconds(raw: bytes) -> float:
    if raw.startswith(b"RIFF"):
        with wave.open(io.BytesIO(raw)) as sound:
            return sound.getnframes() / sound.getframerate()
    with pytest.importorskip("av").open(io.BytesIO(raw)) as sound:
        return sound.duration / 1_000_000


def media_tokens(message: Body) -> int:
    """What pictures and sounds take: 800 for one, 32 for a second."""
    content = message.get("content")
    size = 0
    for part in content if isinstance(content, list) else ():
        size += 800 * (part["type"] == "image_url")
        if part["type"] == "input_audio":
            raw = base64.b64decode(part["input_audio"]["data"])
            size += int(32 * _seconds(raw))
    return size


def request_tokens(body: Body) -> int:
    total = tokens_of(body["tools"]) if body.get("tools") else 0
    for message in body["messages"]:
        total += 4 + tokens_of(_words(message)) + media_tokens(message)
        if calls := message.get("tool_calls"):
            total += tokens_of([call["function"] for call in calls])
    return total


@dataclass
class Seen:
    """One chat request as the model read it."""

    messages: list[Body]
    tools: list[Body]
    tokens: int
    # Messages that the server left out.
    lost: int = 0

    @property
    def text(self) -> str:
        return "\n".join(map(_words, self.messages))

    @property
    def names(self) -> set[str]:
        return {tool["function"]["name"] for tool in self.tools}


@dataclass
class SmallServer:
    """A server of ``kind`` whose model has ``room`` tokens and could have ``most``."""

    kind: str
    room: int
    model: Callable[[Seen], Answer]
    most: int = 40_960
    calls_tools: bool = True
    # Whether it answers anything but chats, as one behind a proxy does not.
    tells: bool = True
    # Called before each answer, for a server that is slow.
    before: Callable[[], None] = lambda: None
    name: str = "small:4b"
    port: int = 0
    seen: list[Seen] = field(default_factory=list)
    refused: list[str] = field(default_factory=list)
    asked: list[str] = field(default_factory=list)
    # The most requests that were there at the same time.
    together: int = 0
    # Whether the model is in memory; Ollama and LM Studio tell its context only then.
    loaded: bool = False
    _here: int = 0
    _turn: threading.Lock = field(default_factory=threading.Lock)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"

    # What the programs tell about themselves

    def about(self, path: str, body: Body | None) -> tuple[int, Any] | None:
        path = path.partition("?")[0]
        self.asked.append(path)
        if not self.tells and path != "/v1/chat/completions":
            return 404, {"error": {"message": "File Not Found"}}
        if path == "/v1/models":
            row: Body = {"id": self.name, "object": "model", "owned_by": self.kind}
            if self.kind == "vllm":
                row["max_model_len"] = self.room
            if self.kind == "llamacpp":
                row["meta"] = {"n_ctx": self.room, "n_ctx_train": self.most}
                row["architecture"] = {"input_modalities": ["text", "audio"]}
            return 200, {"object": "list", "data": [row]}
        match self.kind, path:
            case "ollama", "/api/ps":
                row = {"name": self.name, "context_length": self.room}
                return 200, {"models": [row] if self.loaded else []}
            case "ollama", "/api/generate":
                self.loaded = True
                return 200, {"model": self.name, "response": "", "done_reason": "load"}
            case "ollama", "/api/show":
                caps = ["completion", *(["tools"] if self.calls_tools else [])]
                info = {
                    "general.architecture": "tiny",
                    "tiny.context_length": self.most,
                }
                return 200, {"model_info": info, "capabilities": caps}
            case "llamacpp", "/props":
                caps = {"supports_tools": self.calls_tools}
                settings = {"n_ctx": self.room}
                return 200, {
                    "default_generation_settings": settings,
                    "total_slots": 1,
                    "chat_template_caps": caps,
                }
            case "lmstudio", "/api/v0/models":
                row = {"id": self.name, "max_context_length": self.most}
                row["state"] = "loaded" if self.loaded else "not-loaded"
                if self.loaded:
                    row["loaded_context_length"] = self.room
                return 200, {"object": "list", "data": [row]}
        if path in ("/v1/chat/completions", "/v1/messages"):
            return None
        if self.kind == "lmstudio":
            return 200, {"error": f"Unexpected endpoint or method. (GET {path})"}
        return 404, {"error": {"message": "File Not Found", "type": "not_found_error"}}

    # What they do with a chat

    def chat(self, body: Body) -> tuple[int, Any] | Answer:
        self.loaded = True
        if body.get("tools") and not self.calls_tools:
            return self._refuse(*self._no_tools())
        # In the Messages API the instructions stand beside the messages, and vLLM keeps
        # room for the longest answer that the request allows.
        size = request_tokens(body) + tokens_of(body.get("system") or "")
        if "system" in body and self.kind == "vllm":
            size += body["max_tokens"]
        messages, lost = body["messages"], 0
        if size > self.room:
            if self.kind != "ollama":
                return self._refuse(*self._too_long(size))
            messages, lost = self._cut(body)
        seen = Seen(messages, body.get("tools") or [], 0, lost)
        seen.tokens = request_tokens({"messages": messages, "tools": seen.tools})
        self.seen.append(seen)
        self.before()
        return self.model(seen)

    def _cut(self, body: Body) -> tuple[list[Body], int]:
        """What Ollama's ``chatPrompt`` keeps: system messages and the newest ones."""
        messages = body["messages"]
        for first in range(len(messages)):
            kept = [m for m in messages[:first] if m["role"] == "system"]
            kept += messages[first:]
            size = request_tokens({"messages": kept, "tools": body.get("tools")})
            if size <= self.room or first == len(messages) - 1:
                return kept, len(messages) - len(kept)
        return messages, 0

    def _refuse(self, status: int, body: Any) -> tuple[int, Any]:
        self.refused.append(json.dumps(body))
        return status, body

    def _too_long(self, size: int) -> tuple[int, Any]:
        match self.kind:
            case "llamacpp":
                said = (
                    f"request ({size} tokens) exceeds the available context size "
                    f"({self.room} tokens), try increasing it"
                )
                kind = "exceed_context_size_error"
                more = {"n_prompt_tokens": size, "n_ctx": self.room}
                error = {"code": 400, "message": said, "type": kind, **more}
                return 400, {"error": error}
            case "lmstudio":
                # It has begun to answer when its engine refuses.
                inner = {"message": f"request ({size} tokens) exceeds the available "}
                inner["message"] += f"context size ({self.room} tokens)"
                inner |= {"code": 400, "type": "exceed_context_size_error"}
                inner |= {"n_prompt_tokens": size, "n_ctx": self.room}
                said = "Engine protocol predict request returned 400: "
                said += json.dumps({"error": inner})
                error = {"error": {"message": said}, "message": said}
                return 200, f"event: error\ndata: {json.dumps(error)}\n\n"
        said = (
            f"This model's maximum context length is {self.room} tokens. However, your "
            f"prompt contains at least {size} input tokens, which exceeds this limit "
            "even without any output tokens. Please reduce the length of the input prompt."
        )
        return 400, {"error": {"message": said, "type": "BadRequestError", "code": 400}}

    def _no_tools(self) -> tuple[int, Any]:
        if self.kind == "vllm":
            said = (
                '"auto" tool choice requires --enable-auto-tool-choice and '
                "--tool-call-parser to be set"
            )
            return 400, {"error": {"message": said, "type": "BadRequestError"}}
        if self.kind == "llamacpp":
            said = "tools param requires --jinja flag"
            return 500, {
                "error": {"code": 500, "message": said, "type": "server_error"}
            }
        said = f"registry.ollama.ai/library/{self.name} does not support tools"
        return 400, {"error": {"message": said, "type": "invalid_request_error"}}


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self) -> None:
        self._respond(None)

    def do_POST(self) -> None:
        length = int(self.headers.get("content-length") or 0)
        self._respond(json.loads(self.rfile.read(length) or b"{}"))

    def _respond(self, body: Body | None) -> None:
        fake: SmallServer = self.server.fake
        told = fake.about(self.path, body)
        if told is not None:
            self._send(*told)
            return
        fake._here += 1
        fake.together = max(fake.together, fake._here)
        try:
            with fake._turn:
                answer = fake.chat(body)
        finally:
            fake._here -= 1
        if not isinstance(answer, Answer):
            self._send(*answer)
            return
        if self.path == "/v1/messages":
            events = short_answer(self.path, fake.name, answer.text)
            lines = [f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events]
            self._send(200, "".join(lines))
            return
        rows = answer.lines(fake.name)
        used = fake.seen[-1].tokens
        usage = {"prompt_tokens": used, "completion_tokens": tokens_of(answer.text)}
        usage["total_tokens"] = sum(usage.values())
        rows.append({**rows[0], "choices": [], "usage": usage})
        lines = [f"data: {json.dumps(row)}\n\n" for row in rows]
        self._send(200, "".join([*lines, "data: [DONE]\n\n"]))

    def _send(self, status: int, data: Any) -> None:
        stream = isinstance(data, str)
        payload = (data if stream else json.dumps(data)).encode()
        try:
            self.send_response(status)
            kind = "text/event-stream" if stream else "application/json"
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        except ConnectionError:
            self.close_connection = True

    def log_message(self, format: str, *args: Any) -> None:
        return


@contextmanager
def small_server(kind: str, room: int, model: Callable[[Seen], Answer], **more: Any):
    """Run a :class:`SmallServer` for the block."""
    fake = SmallServer(kind, room, model, **more)
    server = LocalHTTPServer(("127.0.0.1", 0), _Handler)
    server.daemon_threads = True
    server.fake = fake
    fake.port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
    thread.start()
    try:
        yield fake
    finally:
        server.shutdown()
        server.server_close()


__all__ = [
    "KINDS",
    "Seen",
    "SmallServer",
    "media_tokens",
    "request_tokens",
    "small_server",
    "tokens_of",
]
