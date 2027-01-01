"""A model service of three APIs on a loopback port that keeps what a model would read.

It answers by what the newest message says, so that any process may talk to it: each line
``CALL name {json}`` is a call, everything else gets a short text. A creature whose tools
stand in its prompt gets the calls as text. Every answer thinks first and hands the thought
over sealed, which only the service could read. After ``TAKE YOUR TIME`` a chat says all
it has to say and then does not end.
"""

import asyncio
import json
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, StreamingResponse

from kohakuterrarium.parsing.format import BRACKET_FORMAT, format_tool_call_example
from tests.helpers.models.anthropic_stream import MESSAGE, stream_body
from tests.helpers.network.local_server import serving

Row = dict[str, Any]
_USAGE = {"input_tokens": 9, "output_tokens": 9, "total_tokens": 18}


@dataclass
class Asked:
    """One request: ``head`` is all but the conversation, ``rows`` the whole of that.

    ``rows`` has what a request over a socket leaves out because the service holds it.
    """

    way: str
    head: Row
    rows: list[Row]
    headers: dict[str, str]
    # The request went on from an answer instead of telling everything again.
    goes_on: bool = False

    def text(self) -> str:
        return json.dumps(self.rows, ensure_ascii=False)


def _texts(row: Row) -> str:
    """What a row says, whatever the API calls it."""
    content = row.get("content", row.get("output", ""))
    if isinstance(content, list):
        return "\n".join(
            str(part.get("text", part.get("content", ""))) for part in content
        )
    return str(content)


def _wanted(rows: list[Row]) -> list[tuple[str, str]]:
    """The calls that the newest message asks for: name and arguments."""
    last = rows[-1]
    if last.get("role") != "user":
        return []
    lines = [line for line in _texts(last).splitlines() if line.startswith("CALL ")]
    return [tuple(line.split(" ", 2)[1:]) for line in lines]


class RecordingService:
    """Answers chats and keeps them in ``asked``."""

    def __init__(self) -> None:
        self.asked: list[Asked] = []
        # What was sealed for another account cannot be read.
        self.reads_sealed = True
        self.refused = 0
        self.url = ""

    def of(self, words: str) -> list[Asked]:
        """The requests of the creature whose system prompt says ``words``."""
        return [
            one
            for one in self.asked
            if words in json.dumps(one.head) + json.dumps(one.rows[:1])
        ]

    def _take(self, way: str, body: Row, rows: list[Row], headers: Any) -> list[Any]:
        head = {k: v for k, v in body.items() if k not in ("messages", "input")}
        goes_on = head.pop("previous_response_id", None) is not None
        self.asked.append(Asked(way, head, rows, dict(headers), goes_on))
        return _wanted(rows)

    def _said(self) -> tuple[int, str, str]:
        number = len(self.asked)
        return number, f"sealed-{number}", f"Answer {number}."

    def _chat(self, body: Row, headers: Any) -> str:
        wanted = self._take("chat", body, body["messages"], headers)
        number, sealed, text = self._said()
        if wanted and not body.get("tools"):
            text = "\n".join(
                format_tool_call_example(BRACKET_FORMAT, name, json.loads(args))
                for name, args in wanted
            )
            wanted = []
        detail = {"type": "reasoning.encrypted", "data": sealed, "index": 0}
        deltas: list[Row] = [{"role": "assistant", "reasoning_details": [detail]}]
        if wanted:
            deltas.append(
                {
                    "tool_calls": [
                        {
                            "index": at,
                            "id": f"call_{number}_{at}",
                            "type": "function",
                            "function": {"name": name, "arguments": args},
                        }
                        for at, (name, args) in enumerate(wanted)
                    ]
                }
            )
        else:
            deltas.append({"content": text})
        head = {"id": "c", "object": "chat.completion.chunk", "created": 1}
        ends = [None] * len(deltas) + ["tool_calls" if wanted else "stop"]
        rows = [
            {**head, "model": "m", "choices": [choice]}
            for choice in (
                {"index": 0, "delta": delta, "finish_reason": end}
                for delta, end in zip([*deltas, {}], ends)
            )
        ]
        return "".join(f"data: {json.dumps(row)}\n\n" for row in rows) + (
            "data: [DONE]\n\n"
        )

    def _messages(self, body: Row, headers: Any) -> str:
        wanted = self._take("messages", body, body["messages"], headers)
        number, sealed, text = self._said()
        content: list[Row] = [
            {"type": "thinking", "thinking": "", "signature": sealed},
            *(
                {
                    "type": "tool_use",
                    "id": f"toolu_{number}_{at}",
                    "name": name,
                    "input": json.loads(args),
                }
                for at, (name, args) in enumerate(wanted)
            ),
        ]
        if not wanted:
            content.append({"type": "text", "text": text})
        stop = "tool_use" if wanted else "end_turn"
        return stream_body({**MESSAGE, "content": content, "stop_reason": stop})

    def _refusal(self, body: Row) -> Row | None:
        """The error for sealed reasoning that was sent and cannot be read."""
        if self.reads_sealed or "encrypted_content" not in json.dumps(body["input"]):
            return None
        self.refused += 1
        said = "The encrypted content sealed-1 could not be verified."
        return {
            "type": "invalid_request_error",
            "code": "invalid_encrypted_content",
            "message": said,
        }

    def _respond(
        self, way: str, body: Row, held: dict[str, list[Row]], headers: Any
    ) -> Iterator[Row]:
        before = held.get(body.get("previous_response_id") or "", [])
        rows = [*before, *body["input"]]
        wanted = self._take(way, body, rows, headers)
        number, sealed, text = self._said()
        output: list[Row] = [
            {"type": "reasoning", "summary": [], "encrypted_content": sealed}
        ]
        for phase, words in (("commentary", "Looking."), ("final_answer", text)):
            if phase == "commentary" or not wanted:
                part = {"type": "output_text", "text": words}
                row = {"role": "assistant", "content": [part], "phase": phase}
                output.append({"type": "message", **row})
        for at, (name, args) in enumerate(wanted):
            if at:
                output.append({**output[0], "encrypted_content": f"{sealed}-{at}"})
            call = {"type": "function_call", "call_id": f"call_{number}_{at}"}
            output.append({**call, "name": name, "arguments": args})
        name = f"resp_{number}"
        for at, item in enumerate(output):
            item_id = f"item_{number}_{at}"
            place = {"item_id": item_id, "output_index": at, "content_index": 0}
            for part in item.get("content") or ():
                delta = {**place, "delta": part["text"], "logprobs": []}
                yield {"type": "response.output_text.delta", **delta}
            done = {"id": item_id, "status": "completed", **item}
            if done.get("content"):
                done["content"] = [{**p, "annotations": []} for p in done["content"]]
            yield {
                "type": "response.output_item.done",
                "output_index": at,
                "item": done,
            }
        held.clear()
        held[name] = [*rows, *output]
        response = {
            "id": name,
            "object": "response",
            "created_at": 1,
            "model": body["model"],
            "status": "completed",
            "output": [],
            "parallel_tool_calls": True,
            "tool_choice": "auto",
            "tools": [],
            "usage": {
                **_USAGE,
                "input_tokens_details": {"cached_tokens": 0},
                "output_tokens_details": {"reasoning_tokens": 1},
            },
        }
        yield {"type": "response.completed", "response": response}

    def app(self) -> FastAPI:
        app = FastAPI()

        def stream(text: str | AsyncIterator[str]) -> StreamingResponse:
            pieces = iter([text]) if isinstance(text, str) else text
            return StreamingResponse(pieces, media_type="text/event-stream")

        async def without_end(text: str) -> AsyncIterator[str]:
            yield "\n\n".join(text.split("\n\n")[:-3]) + "\n\n"
            await asyncio.Event().wait()

        @app.post("/v1/chat/completions")
        async def chat(request: Request):
            body = await request.json()
            said = self._chat(body, request.headers)
            waits = "TAKE YOUR TIME" in _texts(body["messages"][-1])
            return stream(without_end(said) if waits else said)

        @app.post("/v1/messages")
        async def messages(request: Request):
            return stream(self._messages(await request.json(), request.headers))

        @app.post("/codex/responses")
        async def respond(request: Request):
            body = await request.json()
            if error := self._refusal(body):
                return JSONResponse({"error": error}, 400)
            events = self._respond("responses", body, {}, request.headers)
            return stream(
                "".join(
                    f"event: {e['type']}\ndata: "
                    f"{json.dumps({**e, 'sequence_number': n})}\n\n"
                    for n, e in enumerate(events)
                )
            )

        @app.websocket("/codex/responses")
        async def converse(ws: WebSocket):
            await ws.accept()
            held: dict[str, list[Row]] = {}
            try:
                while True:
                    body = await ws.receive_json()
                    body.pop("type", None)
                    if error := self._refusal(body):
                        await ws.send_json(
                            {"type": "error", "status": 400, "error": error}
                        )
                        continue
                    events = self._respond("socket", body, held, ws.headers)
                    for number, event in enumerate(events):
                        await ws.send_json({**event, "sequence_number": number})
            except WebSocketDisconnect:
                return

        return app


@contextmanager
def recording_service() -> Iterator[RecordingService]:
    """Run a :class:`RecordingService` for the block."""
    service = RecordingService()
    with serving(service.app()) as url:
        service.url = url
        yield service


__all__ = ["Asked", "RecordingService", "recording_service"]
