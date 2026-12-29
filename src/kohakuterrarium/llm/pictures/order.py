"""What is ordered from a picture model, and what comes back."""

import asyncio
import base64
import binascii
import io
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any
from urllib.parse import urlsplit

from kohakuterrarium.errors import KTError
from kohakuterrarium.llm.message import ImagePart
from kohakuterrarium.llm.pictures.models import Abilities
from kohakuterrarium.llm.recovery.service import answer_of
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.policies import host_switched_at
from kohakuterrarium.utils.outside.clients import async_client

httpx = deferred_module("httpx")
Image = deferred_module("PIL.Image")

# The answer comes in one piece, after up to several minutes without a byte.
ANSWER_WAIT_S = 600.0
CONNECT_WAIT_S = 30.0
MAX_PICTURE_BYTES = 64 * 1024 * 1024

_QUALITIES = ("low", "medium", "high")
_DATA = re.compile(r"data:(image/[\w.+-]+);base64,(.*)", re.DOTALL)

# Why an address may not be opened; None when it may.
Refuses = Callable[[str], str | None]


class PictureError(KTError):
    """A picture that was not drawn.

    ``status_code`` and ``body`` are those of the answer, if there was one.
    """

    def __init__(
        self, message: str, status_code: int | None = None, body: Any = None
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.body = body


@dataclass(frozen=True)
class PictureOrder:
    """What to draw. ``images`` are ``data:`` or ``https:`` URLs to work from."""

    prompt: str
    images: tuple[str, ...] = ()
    transparent: bool = False
    ratio: str = ""
    size: str = ""
    quality: str = ""
    count: int = 1
    gif: Mapping[str, int] | None = None


@dataclass(frozen=True)
class Drawn:
    """The pictures of one request, and what the service counted for them."""

    parts: list[ImagePart]
    answer: Mapping[str, Any] = field(default_factory=dict)


def fitted(
    order: PictureOrder, can: Abilities, name: str
) -> tuple[PictureOrder, list[str]]:
    """``order`` as a model that ``can`` do so much takes it, and what it leaves out.

    Raises ``ValueError`` for what would be drawn wrongly.
    """
    if not order.prompt.strip():
        raise ValueError("prompt is required")
    if len(order.images) > can.references:
        raise ValueError(f"{name} takes at most {can.references} images to work from")
    if order.transparent and not can.transparent:
        raise ValueError(
            f"{name} draws no transparent background; ask for a plain one instead"
        )
    if order.gif is not None and not can.gif:
        raise ValueError(f"{name} makes no GIF")
    left: list[str] = []
    changes: dict[str, Any] = {"prompt": order.prompt.strip()}
    if order.ratio and not can.ratios:
        changes |= {
            "ratio": "",
            "prompt": f"{changes['prompt']}\n\nAspect ratio: {order.ratio}.",
        }
    elif order.ratio and order.ratio not in can.ratios:
        raise ValueError(f"{name} draws these aspect ratios: {', '.join(can.ratios)}")
    if order.size and not can.sizes:
        changes["size"] = ""
        left.append(f"{name} chooses the resolution itself.")
    elif order.size and order.size not in can.sizes:
        raise ValueError(f"{name} draws these resolutions: {', '.join(can.sizes)}")
    if order.quality and order.quality not in _QUALITIES:
        raise ValueError(f"quality is one of: {', '.join(_QUALITIES)}")
    if order.quality and not can.qualities:
        changes["quality"] = ""
        left.append(f"{name} chooses the quality itself.")
    elif order.quality and order.quality not in can.qualities:
        changes["quality"] = can.qualities[-1]
    return replace(order, **changes), left


async def ask(
    url: str,
    *,
    headers: Mapping[str, str],
    transport: Any = None,
    **body: Any,
) -> dict[str, Any]:
    """POST ``body`` (``json``, or ``data`` with ``files``) and wait for the whole answer."""
    wait = httpx.Timeout(ANSWER_WAIT_S, connect=CONNECT_WAIT_S)
    try:
        async with async_client(
            timeout=wait, transport=transport, follow_redirects=False
        ) as client:
            response = await client.post(url, headers=dict(headers), **body)
    except httpx.LocalProtocolError as exc:
        # Its words repeat the key.
        raise PictureError("the key has a character that no key has") from exc
    except httpx.TransportError as exc:
        why = str(exc) or type(exc).__name__
        raise PictureError(f"the picture was not drawn: {why}") from exc
    if not response.is_success:
        answer = answer_of(response)
        said = answer.body
        raise PictureError(
            f"the picture was not drawn (HTTP {response.status_code}): {_words(said)}",
            response.status_code,
            said,
        ) from answer
    try:
        data = response.json()
    except ValueError as exc:
        raise PictureError("the answer of the service is not JSON") from exc
    if not isinstance(data, dict):
        raise PictureError("the answer of the service holds no picture")
    return data


def _words(body: Any) -> str:
    error = body.get("error") if isinstance(body, dict) else None
    if isinstance(error, dict):
        error = error.get("message")
    return str(error or body or "")[:500]


async def opened(
    url: str, refuses: Refuses, transport: Any = None
) -> tuple[bytes, str]:
    """The bytes and the type of a picture at a ``data:`` or ``http(s):`` URL."""
    if found := _DATA.fullmatch(url):
        try:
            return base64.b64decode(found[2]), found[1]
        except binascii.Error as exc:
            raise PictureError("a picture could not be read") from exc
    if urlsplit(url).scheme not in ("http", "https"):
        raise PictureError("a picture could not be read")
    if reason := refuses(url):
        reason += host_switched_at(reason)
        raise PictureError(f"SandboxViolation[network]: image_gen: {reason}")
    data = bytearray()
    try:
        async with (
            async_client(timeout=60.0, transport=transport) as client,
            client.stream("GET", url) as response,
        ):
            if not response.is_success:
                raise PictureError(
                    f"a picture is not there: HTTP {response.status_code}"
                )
            async for chunk in response.aiter_bytes():
                data += chunk
                if len(data) > MAX_PICTURE_BYTES:
                    raise PictureError("a picture is too large")
            kind = response.headers.get("content-type", "").partition(";")[0].strip()
    except httpx.TransportError as exc:
        raise PictureError(f"a picture was not loaded: {exc}") from exc
    return bytes(data), kind if kind.startswith("image/") else _kind_of(bytes(data))


def _kind_of(data: bytes) -> str:
    try:
        with Image.open(io.BytesIO(data)) as picture:
            return Image.MIME.get(picture.format or "", "image/png")
    except OSError as exc:
        raise PictureError("the service sent something that is no picture") from exc


async def still(url: str, refuses: Refuses, transport: Any = None) -> tuple[bytes, str]:
    """:func:`opened`, with a GIF as PNG: the services take no GIF to work from."""
    data, kind = await opened(url, refuses, transport)
    if kind == "image/gif":
        return await asyncio.to_thread(_as_png, data), "image/png"
    return data, kind


def _as_png(data: bytes) -> bytes:
    kept = io.BytesIO()
    try:
        with Image.open(io.BytesIO(data)) as picture:
            picture.convert("RGBA").save(kept, format="PNG")
    except OSError as exc:
        raise PictureError("a picture could not be read") from exc
    return kept.getvalue()


def part_of(encoded: str, kind: str, model: str) -> ImagePart:
    """A drawn picture as the conversation holds it."""
    return ImagePart(
        url=f"data:{kind};base64,{encoded}",
        detail="auto",
        source_type="image_gen",
        source_name=model,
    )


__all__ = [
    "Drawn",
    "PictureError",
    "PictureOrder",
    "Refuses",
    "ask",
    "fitted",
    "opened",
    "part_of",
    "still",
]
