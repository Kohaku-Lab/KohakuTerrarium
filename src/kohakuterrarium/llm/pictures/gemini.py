"""Gemini's own ``generateContent``, for the models that draw."""

import base64
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import quote

from kohakuterrarium.llm.pictures.order import (
    Drawn,
    PictureError,
    PictureOrder,
    Refuses,
    ask,
    part_of,
    still,
)

_VERSION = re.compile(r"/v\d+[a-z]*\d*$")


def address(base_url: str, model: str) -> str:
    """Where ``model`` is asked: beside the OpenAI-compatible address of a provider,
    or below an address of one's own."""
    base = base_url.rstrip("/").removesuffix("/openai").rstrip("/")
    if not base.endswith("/v1beta"):
        base = _VERSION.sub("", base) + "/v1beta"
    name = quote(model.removeprefix("models/"), safe="-._~")
    return f"{base}/models/{name}:generateContent"


async def draw(
    order: PictureOrder,
    *,
    model: str,
    base_url: str,
    key: str,
    refuses: Refuses,
    transport: Any = None,
) -> Drawn:
    """Draw ``order``, or change its pictures."""
    parts: list[dict[str, Any]] = [{"text": order.prompt}]
    for url in order.images:
        data, kind = await still(url, refuses)
        encoded = base64.b64encode(data).decode("ascii")
        parts.append({"inlineData": {"mimeType": kind, "data": encoded}})
    picture = {
        "aspectRatio": order.ratio,
        "imageSize": order.size,
        "background": "TRANSPARENT" if order.transparent else "",
    }
    wanted: dict[str, Any] = {"responseModalities": ["TEXT", "IMAGE"]}
    if picture := {name: value for name, value in picture.items() if value}:
        wanted["imageConfig"] = picture
    answer = await ask(
        address(base_url, model),
        headers={"x-goog-api-key": key},
        json={
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": wanted,
        },
        transport=transport,
    )
    return Drawn(_pictures(answer, model), {"usage": usage_of(answer)})


def _pictures(answer: Mapping[str, Any], model: str) -> list[Any]:
    """The drawn pictures, without the drafts of its thinking; raises with its reason."""
    said, found = [], []
    candidates = answer.get("candidates") or []
    for candidate in candidates:
        for part in (candidate.get("content") or {}).get("parts") or ():
            if part.get("thought"):
                continue
            data = part.get("inlineData") or part.get("inline_data") or {}
            if data.get("data"):
                kind = data.get("mimeType") or data.get("mime_type") or "image/png"
                found.append(part_of(data["data"], kind, model))
            elif part.get("text"):
                said.append(part["text"].strip())
    if found:
        return found
    feedback = answer.get("promptFeedback") or {}
    first = candidates[0] if candidates else {}
    reason = feedback.get("blockReason") or first.get("finishReason") or ""
    words = feedback.get("blockReasonMessage") or first.get("finishMessage") or ""
    words = words or " ".join(said)
    why = ": ".join(one for one in (reason, words[:500]) if one)
    raise PictureError(f"{model} drew no picture" + (f": {why}" if why else ""))


def usage_of(answer: Mapping[str, Any]) -> dict[str, Any]:
    """What was counted, in the names of OpenAI's images endpoint."""
    counted = answer.get("usageMetadata") or {}
    made = _pictures_in(counted.get("candidatesTokensDetails"))
    made = made or _number(counted, "candidatesTokenCount")
    return {
        "input_tokens": _number(counted, "promptTokenCount"),
        "input_tokens_details": {
            "image_tokens": _pictures_in(counted.get("promptTokensDetails"))
        },
        "output_tokens": _number(counted, "candidatesTokenCount")
        + _number(counted, "thoughtsTokenCount"),
        "output_tokens_details": {"image_tokens": made},
    }


def _number(counted: Mapping[str, Any], name: str) -> int:
    value = counted.get(name)
    return value if type(value) is int and value > 0 else 0


def _pictures_in(details: Any) -> int:
    rows = [one for one in details or () if one.get("modality") == "IMAGE"]
    return sum(_number(one, "tokenCount") for one in rows)


__all__ = ["address", "draw", "usage_of"]
