"""The endpoint ``audio/transcriptions`` as OpenAI has it, and Groq, OpenRouter, Mistral
and the servers for one's own computer after it."""

import asyncio
from typing import Any

from kohakuterrarium.llm.pictures.models import OPENAI_HOST, OPENROUTER_HOST
from kohakuterrarium.llm.recovery.errors import retry_after
from kohakuterrarium.llm.recovery.service import answer_of
from kohakuterrarium.llm.voice.models import MISTRAL_HOST
from kohakuterrarium.llm.voice.service import Heard, VoiceError
from kohakuterrarium.llm.voice.words import as_prompt
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.outside.clients import async_client

httpx = deferred_module("httpx")

# 25 MB is the most of one request, a little less than 14 minutes of sound.
LONGEST_S = 720.0
_ANSWER_WAIT_S = 180.0
_CONNECT_WAIT_S = 15.0
# The limit of a minute is waited for, that of a day is told.
_WAITED_FOR_S = 15.0
_WAITS = 3
# Whisper reads 224 tokens of a text before the recording and no more.
_PROMPT_TOKENS = 200
# Languages OpenAI names with their country.
_WITH_COUNTRY = ("zh-tw", "zh-cn", "zh-hk")


def fields(heard: Heard, host: str) -> dict[str, Any]:
    """What goes along with the file, as the service at ``host`` names it."""
    model, language = heard.model, heard.language.lower()
    short = language.partition("-")[0]
    said: dict[str, Any] = {"model": model}
    knows_words = host == OPENAI_HOST and model.startswith("gpt-transcribe")
    if knows_words or host == MISTRAL_HOST:
        mark = "[]" if knows_words else ""
        if short:
            code = language if knows_words and language in _WITH_COUNTRY else short
            said[f"languages{mark}"] = [code] if short == "en" else [code, "en"]
        if heard.words:
            name = "keywords[]" if knows_words else "context_bias"
            said[name] = list(heard.words)
        return said
    if short:
        said["language"] = short
    if host == OPENROUTER_HOST and "whisper" not in model:
        if heard.words:
            said["keyterms[]"] = list(heard.words)
    elif prompt := as_prompt(heard.words, language, _PROMPT_TOKENS):
        said["prompt"] = prompt
    said["response_format"] = "json"
    return said


async def transcribe(
    heard: Heard,
    *,
    base_url: str,
    host: str,
    key: str,
    waits_most: int = _WAITS,
    transport: Any = None,
) -> str:
    """What the service at ``base_url`` hears in the recording.

    When it takes no more requests for some seconds, they are waited for, as often as
    ``waits_most``.
    """
    waits = 0
    while True:
        try:
            return await _asked(heard, base_url, host, key, transport)
        except VoiceError as exc:
            if waits >= waits_most or not 0 < exc.wait <= _WAITED_FOR_S:
                raise
            waits += 1
            await asyncio.sleep(exc.wait)


async def _asked(
    heard: Heard, base_url: str, host: str, key: str, transport: Any
) -> str:
    wait = httpx.Timeout(_ANSWER_WAIT_S, connect=_CONNECT_WAIT_S)
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    url = f"{base_url.rstrip('/')}/audio/transcriptions"
    try:
        async with async_client(timeout=wait, transport=transport) as client:
            answer = await client.post(
                url,
                headers=headers,
                data=fields(heard, host),
                files={"file": ("speech.wav", heard.sound.data, "audio/wav")},
            )
    except httpx.LocalProtocolError as exc:
        # Its words repeat the key.
        raise VoiceError("the key has a character that no key has", "bad_key") from exc
    except httpx.TimeoutException as exc:
        raise VoiceError(f"{host} did not answer in time", "unreachable") from exc
    except httpx.TransportError as exc:
        why = str(exc) or type(exc).__name__
        raise VoiceError(f"{host} was not reached: {why}", "unreachable") from exc
    if not answer.is_success:
        raise _refused(answer, host)
    try:
        text = answer.json()["text"]
    except (ValueError, KeyError, TypeError) as exc:
        raise VoiceError(f"the answer of {host} holds no text") from exc
    return str(text or "").strip()


def _refused(answer: Any, host: str) -> VoiceError:
    codes = {401: "bad_key", 403: "bad_key", 413: "too_long", 429: "too_many"}
    code = codes.get(answer.status_code, "failed")
    try:
        said = answer.json()
    except ValueError:
        said = answer.text
    error = said.get("error", said) if isinstance(said, dict) else said
    if isinstance(error, dict):
        error = error.get("message") or error
    # A service may repeat the key it was given.
    why = "" if code == "bad_key" else f": {str(error)[:300]}"
    wait = 0.0
    if code == "too_many":
        said = httpx.HTTPStatusError("", request=answer.request, response=answer)
        wait = max(0.0, retry_after(said) or 0.0)
    refused = VoiceError(f"{host} answered HTTP {answer.status_code}{why}", code, wait)
    refused.__cause__ = answer_of(answer)
    return refused


__all__ = ["LONGEST_S", "fields", "transcribe"]
