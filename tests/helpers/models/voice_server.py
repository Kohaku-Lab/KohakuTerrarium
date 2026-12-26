"""The services that write recordings down, as their makers document them, on a loopback port.

They are told apart by the host a request names, and refuse a field that the documentation
of that service does not know.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

import numpy as np
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from kohakuterrarium.llm.voice.sound import Sound
from tests.helpers.network.local_server import lead_hosts_to, serving

OPENAI = "api.openai.com"
GROQ = "api.groq.com"
MISTRAL = "api.mistral.ai"
OPENROUTER = "openrouter.ai"
_FIELDS = {
    OPENAI: {"model", "keywords[]", "languages[]", "response_format", "temperature"},
    GROQ: {"model", "language", "prompt", "response_format", "temperature"},
    MISTRAL: {"model", "languages", "context_bias", "temperature"},
    OPENROUTER: {"model", "language", "prompt", "keyterms[]", "response_format"},
}


def speech(seconds: float = 2.0, pause_at: tuple[float, ...] = ()) -> bytes:
    """A WAV file as the page makes it: a tone, with half a second of silence at each
    of ``pause_at``."""
    time = np.arange(int(16_000 * seconds)) / 16_000
    tone = 0.3 * np.sin(2 * np.pi * 220 * time)
    for at in pause_at:
        tone[(time >= at) & (time < at + 0.5)] = 0
    return Sound.of((tone * 32767).astype("<i2")).data


@dataclass
class HeardRequest:
    host: str
    key: str
    said: dict[str, list[str]]
    seconds: float


class VoiceServer:
    def __init__(self) -> None:
        self.asked: list[HeardRequest] = []
        # What the next recordings hold, one each; the last one stays.
        self.texts = ["ok"]
        # For the next request, or for all while ``is_down``: status, body and headers.
        self.refusal: tuple | None = None
        self.is_down = False
        self.app = FastAPI()
        for path in ("/v1", "/openai/v1", "/api/v1"):
            self.app.post(f"{path}/audio/transcriptions")(self._write_down)

    async def _write_down(self, request: Request) -> Any:
        host = request.url.hostname
        said: dict[str, list[str]] = {}
        sound = b""
        for name, value in (await request.form()).multi_items():
            if isinstance(value, str):
                said.setdefault(name, []).append(value)
            else:
                sound = await value.read()
        key = request.headers.get("authorization", "").removeprefix("Bearer ")
        self.asked.append(HeardRequest(host, key, said, Sound(sound).seconds))
        if refusal := self.refusal:
            if not self.is_down:
                self.refusal = None
            return JSONResponse(refusal[1], refusal[0], *refusal[2:])
        known = _FIELDS.get(host)
        if known is not None and (unknown := said.keys() - known):
            message = f"Unknown parameter: {sorted(unknown)}"
            return JSONResponse({"error": {"message": message}}, 400)
        text = self.texts.pop(0) if len(self.texts) > 1 else self.texts[0]
        return {"text": text}


@contextmanager
def voice_server(monkeypatch: Any = None) -> Iterator[VoiceServer]:
    """Run it for the block; with ``monkeypatch`` in the place of the real services."""
    fake = VoiceServer()
    with serving(fake.app) as url:
        fake.url = url
        if monkeypatch is not None:
            lead_hosts_to(monkeypatch, url, OPENAI, GROQ, MISTRAL, OPENROUTER)
        yield fake


__all__ = [
    "GROQ",
    "MISTRAL",
    "OPENAI",
    "OPENROUTER",
    "HeardRequest",
    "VoiceServer",
    "speech",
    "voice_server",
]
