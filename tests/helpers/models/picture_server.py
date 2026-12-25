"""The services that draw, as their makers document them, on a loopback port.

One app answers for OpenAI, OpenRouter and Gemini by the host a request names. It refuses
what the documentation does not know, so that a field of another service is found.
"""

import base64
import io
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from PIL import Image

from tests.helpers.network.local_server import lead_hosts_to, serving

OPENAI = "api.openai.com"
OPENROUTER = "openrouter.ai"
GEMINI = "generativelanguage.googleapis.com"
FILES = "files.openrouter.ai"

_OPENAI_FIELDS = {
    *("model", "prompt", "n", "size", "quality", "background", "output_format"),
    *("frame_count", "frame_duration_ms"),
}
_OPENROUTER_FIELDS = {
    *("model", "prompt", "n", "resolution", "aspect_ratio", "quality", "background"),
    *("output_format", "input_references"),
}
_GEMINI_IMAGE = {"aspectRatio", "imageSize", "background"}


def picture(color: str = "red", kind: str = "PNG") -> bytes:
    kept = io.BytesIO()
    Image.new("RGB", (8, 8), color).save(kept, format=kind)
    return kept.getvalue()


def inline(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


@dataclass
class Asked:
    """One request: who was asked, for which model, with what."""

    host: str
    path: str
    key: str
    body: dict[str, Any]
    pictures: list[bytes] = field(default_factory=list)


class PictureServer:
    def __init__(self) -> None:
        self.asked: list[Asked] = []
        self.colors = iter(())
        # While set, an answer waits for it.
        self.hold: threading.Event | None = None
        self.arrived = threading.Event()
        self.gone = threading.Event()
        # The next answer refuses with this.
        self.refusal: tuple[int, dict[str, Any]] | None = None
        self.app = FastAPI()
        self.app.post("/v1/images/generations")(self._openai)
        self.app.post("/v1/images/edits")(self._edits)
        self.app.post("/api/v1/images/generations")(self._openrouter)
        self.app.post("/v1beta/models/{name}:generateContent")(self._gemini)
        self.app.get("/drawn/{color}.webp")(self._file)

    @property
    def last(self) -> Asked:
        return self.asked[-1]

    def next_picture(self) -> bytes:
        return picture(next(self.colors, "red"))

    async def _took(self, request: Request, asked: Asked) -> Any:
        self.asked.append(asked)
        self.arrived.set()
        while self.hold is not None and not self.hold.is_set():
            if await request.is_disconnected():
                self.gone.set()
                return JSONResponse({}, 499)
        if refusal := self.refusal:
            self.refusal = None
            return JSONResponse(refusal[1], refusal[0])
        return None

    def _bearer(self, request: Request) -> str:
        return request.headers.get("authorization", "").removeprefix("Bearer ")

    async def _openai(self, request: Request) -> Any:
        body = await request.json()
        return await self._drawn(request, body, [], _OPENAI_FIELDS)

    async def _edits(self, request: Request) -> Any:
        form = await request.form()
        files, body = [], {}
        for name, value in form.multi_items():
            if isinstance(value, str):
                body[name] = value
            elif name in ("image", "image[]"):
                files.append(await value.read())
        if not files:
            return _wrong("image is required")
        return await self._drawn(request, body, files, _OPENAI_FIELDS)

    async def _drawn(
        self, request: Request, body: dict, files: list[bytes], known: set[str]
    ) -> Any:
        asked = Asked(
            request.url.hostname, request.url.path, self._bearer(request), body, files
        )
        if answer := await self._took(request, asked):
            return answer
        if unknown := body.keys() - known:
            return _wrong(f"Unknown parameter: {sorted(unknown)}")
        if size := body.get("size"):
            wide, high = map(int, size.split("x"))
            if wide % 16 or high % 16 or not 655_360 <= wide * high <= 8_294_400:
                return _wrong(f"Invalid size: {size}")
        count = int(body.get("n", 1))
        usage = {"input_tokens": 1000, "output_tokens": 2000 * count}
        usage["input_tokens_details"] = {"image_tokens": 400, "text_tokens": 600}
        data = [{"b64_json": inline(self.next_picture())} for _ in range(count)]
        return {"created": 1, "output_format": "png", "data": data, "usage": usage}

    async def _openrouter(self, request: Request) -> Any:
        body = await request.json()
        asked = Asked(OPENROUTER, request.url.path, self._bearer(request), body)
        if answer := await self._took(request, asked):
            return answer
        if unknown := body.keys() - _OPENROUTER_FIELDS:
            return _wrong(f"Unknown parameter: {sorted(unknown)}")
        # The picture lies at an address; dollars are named.
        return {
            "created": 1,
            "data": [{"url": f"https://{FILES}/drawn/{next(self.colors)}.webp"}],
            "usage": {"prompt_tokens": 0, "completion_tokens": 4175, "cost": 0.04},
        }

    async def _file(self, color: str) -> Response:
        return Response(picture(color, "WEBP"), media_type="image/webp")

    async def _gemini(self, name: str, request: Request) -> Any:
        body = await request.json()
        key = request.headers.get("x-goog-api-key", "")
        parts = [part for one in body["contents"] for part in one["parts"]]
        files = [
            base64.b64decode(one["inlineData"]["data"])
            for one in parts
            if "inlineData" in one
        ]
        asked = Asked(request.url.hostname, name, key, body, files)
        if answer := await self._took(request, asked):
            return answer
        config = body["generationConfig"]
        if unknown := config.get("imageConfig", {}).keys() - _GEMINI_IMAGE:
            return _wrong(f"Unknown name {sorted(unknown)}")
        if "IMAGE" not in config["responseModalities"]:
            return _wrong("no picture was asked for")
        if "forbidden" in parts[0]["text"]:
            return {"candidates": [{"finishReason": "IMAGE_SAFETY", "content": {}}]}
        draft = {"mimeType": "image/png", "data": inline(picture("white"))}
        drawn = {"mimeType": "image/png", "data": inline(self.next_picture())}
        content = [
            {"thought": True, "inlineData": draft},
            {"text": "Here it is."},
            {"inlineData": drawn},
        ]
        return {
            "candidates": [{"content": {"parts": content}, "finishReason": "STOP"}],
            "usageMetadata": {
                "promptTokenCount": 1000,
                "candidatesTokenCount": 2100,
                "thoughtsTokenCount": 900,
                "candidatesTokensDetails": [{"modality": "IMAGE", "tokenCount": 2000}],
            },
        }


def _wrong(message: str) -> JSONResponse:
    return JSONResponse({"error": {"message": message}}, 400)


@contextmanager
def picture_server(monkeypatch: Any) -> Iterator[PictureServer]:
    """Run it for the block, in the place of the real services."""
    fake = PictureServer()
    with serving(fake.app) as url:
        lead_hosts_to(monkeypatch, url, OPENAI, OPENROUTER, GEMINI, FILES)
        yield fake


__all__ = [
    "Asked",
    "GEMINI",
    "OPENAI",
    "OPENROUTER",
    "PictureServer",
    "inline",
    "picture",
    "picture_server",
]
