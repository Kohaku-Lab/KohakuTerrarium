"""The OpenAI Images endpoints with a key, as OpenAI, OpenRouter, xAI and others offer them.

Each takes the same words at ``images/generations``; how pictures to work from and the
shape are named differs, see :func:`manner_of`.
"""

import base64
from typing import Any

from kohakuterrarium.llm.codex.image.client import gif_options
from kohakuterrarium.llm.pictures.models import OPENROUTER_HOST, XAI_HOSTS
from kohakuterrarium.llm.pictures.order import (
    Drawn,
    PictureError,
    PictureOrder,
    Refuses,
    ask,
    opened,
    part_of,
    still,
)

# Edges in pixels: multiples of 16, none over 3840, at most 8,294,400 pixels in all.
_LONG_EDGE = {"1K": 1536, "2K": 2048, "4K": 3840}
_MOST_PIXELS = 8_294_400
_SUFFIX = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}


def manner_of(host: str) -> str:
    """How the service at ``host`` differs: ``openrouter``, ``xai`` or ``openai``."""
    if host == OPENROUTER_HOST:
        return "openrouter"
    return "xai" if host in XAI_HOSTS else "openai"


def pixels(ratio: str, size: str) -> str:
    """``ratio`` and ``size`` as OpenAI takes them: ``1536x1024``."""
    wide, _, high = (ratio or "1:1").partition(":")
    shape = float(wide) / float(high)
    long = 1024 if size in ("", "1K") and shape == 1 else _LONG_EDGE[size or "1K"]
    width, height = (long, long / shape) if shape >= 1 else (long * shape, long)
    shrink = min(1.0, (_MOST_PIXELS / (width * height)) ** 0.5)
    return "{}x{}".format(*(int(edge * shrink) // 16 * 16 for edge in (width, height)))


async def draw(
    order: PictureOrder,
    *,
    model: str,
    base_url: str,
    key: str,
    manner: str,
    refuses: Refuses,
    transport: Any = None,
) -> Drawn:
    """Draw ``order``, or change its pictures."""
    base = base_url.rstrip("/")
    headers = {"Authorization": f"Bearer {key}"}
    body: dict[str, Any] = {"model": model, "prompt": order.prompt}
    if order.count > 1:
        body["n"] = order.count
    if order.quality:
        body["quality"] = order.quality
    if order.transparent:
        body |= {"background": "transparent", "output_format": "png"}
    if order.gif is not None:
        body |= {"output_format": "gif", **gif_options(order.gif)}
    path, sent = "images/generations", {"json": body}
    if manner == "openai":
        if order.ratio or order.size:
            body["size"] = pixels(order.ratio, order.size)
        if order.images:
            path = "images/edits"
            files = [await _file(i, url, refuses) for i, url in enumerate(order.images)]
            field = "image[]" if len(files) > 1 else "image"
            words = {name: str(value) for name, value in body.items()}
            sent = {"data": words, "files": [(field, one) for one in files]}
    else:
        body |= {"aspect_ratio": order.ratio} if order.ratio else {}
        if order.size:
            xai = manner == "xai"
            body["resolution"] = order.size.lower() if xai else order.size
        if manner == "xai":
            body["response_format"] = "b64_json"
        if order.images and manner == "xai":
            path = "images/edits"
            body |= xai_pictures(order.images)
        elif order.images:
            body["input_references"] = [
                {"type": "image_url", "image_url": {"url": url}} for url in order.images
            ]
    answer = await ask(f"{base}/{path}", headers=headers, transport=transport, **sent)
    return Drawn(await _parts(answer, model, refuses, transport), answer)


def xai_pictures(urls: tuple[str, ...]) -> dict[str, Any]:
    """The pictures to work from, as xAI names one or several."""
    named = [{"url": url, "type": "image_url"} for url in urls]
    return {"image": named[0]} if len(named) == 1 else {"images": named}


async def _file(index: int, url: str, refuses: Refuses) -> tuple[str, bytes, str]:
    data, kind = await still(url, refuses)
    return f"picture-{index + 1}.{_SUFFIX.get(kind, 'png')}", data, kind


async def _parts(
    answer: dict[str, Any], model: str, refuses: Refuses, transport: Any
) -> list[Any]:
    """The pictures of an answer, which holds each itself or tells where it lies."""
    parts = []
    fmt = str(answer.get("output_format") or "png").lower()
    for item in answer.get("data") or ():
        if not isinstance(item, dict):
            continue
        kind = item.get("media_type") or item.get("mime_type")
        encoded = item.get("b64_json")
        if not encoded and (url := item.get("url")):
            data, kind = await opened(str(url), refuses, transport)
            encoded = base64.b64encode(data).decode("ascii")
        if encoded:
            kind = str(kind or f"image/{'jpeg' if fmt == 'jpg' else fmt}")
            parts.append(part_of(encoded, kind, model))
    if not parts:
        raise PictureError("the answer of the service holds no picture")
    return parts


__all__ = ["draw", "manner_of", "pixels", "xai_pictures"]
