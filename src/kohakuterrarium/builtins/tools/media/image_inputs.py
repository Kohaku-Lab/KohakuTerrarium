"""Input images for ``image_gen`` edits: local files and recent conversation images."""

import asyncio
import base64
import hashlib
import io
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.tools.media.svg import draw_svg
from kohakuterrarium.llm.media.artifacts import resolve_artifact_url
from kohakuterrarium.llm.media.reference import file_reference_path
from kohakuterrarium.session.pearls.book import pearl_book
from kohakuterrarium.utils.deferred import deferred_module

PIL = deferred_module("PIL")
Image = deferred_module("PIL.Image")

MAX_INPUT_BYTES = 20 * 1024 * 1024
MAX_INPUT_SIDE = 2048
_MIME = {
    "PNG": "image/png",
    "JPEG": "image/jpeg",
    "WEBP": "image/webp",
    "GIF": "image/gif",
}
_PEARL = re.compile(r"[ip]_[0-9a-f]{12,16}(?:@v?\d+)?")


class ImageInputError(ValueError):
    """An input image that cannot be sent; the message is for the model."""


def size_of(parts: Iterable[Any]) -> str:
    """The pixels of the first inline picture, as "1024x1536"; empty when unreadable."""
    for part in parts:
        head, _, encoded = getattr(part, "url", "").partition(";base64,")
        if not head.startswith("data:image/"):
            continue
        try:
            with Image.open(io.BytesIO(base64.b64decode(encoded))) as picture:
                return "{}x{}".format(*picture.size)
        except (OSError, ValueError, Image.DecompressionBombError):
            return ""
    return ""


def png_url(data: bytes) -> str:
    """The ``data:`` URL of a PNG."""
    return f"data:image/png;base64,{base64.b64encode(data).decode('ascii')}"


def file_picture(path: Path) -> tuple[str, str]:
    """:func:`file_data_url` and the content hash of the file."""
    url = file_data_url(path)
    return url, hashlib.sha256(path.read_bytes()).hexdigest()


def file_data_url(path: Path) -> str:
    """A ``data:`` URL for a local image, see :func:`data_url`."""
    if not path.is_file():
        raise ImageInputError(f"image not found: {path}")
    if path.stat().st_size > MAX_INPUT_BYTES:
        raise ImageInputError(
            f"image too large (max {MAX_INPUT_BYTES // (1024 * 1024)}MB): {path}"
        )
    return data_url(path.read_bytes(), str(path))


def data_url(data: bytes, name: str) -> str:
    """A ``data:`` URL for an image, downscaled to ``MAX_INPUT_SIDE``; an SVG as PNG.

    ``name`` is what an error calls it.
    """
    if data.lstrip(b"\xef\xbb\xbf \t\r\n").startswith((b"<svg", b"<?xml", b"<!--")):
        data = draw_svg(data) or data
    try:
        with Image.open(io.BytesIO(data)) as image:
            fmt = image.format
            image.load()
            if fmt not in _MIME:
                raise ImageInputError(f"unsupported image format {fmt}: {name}")
            if max(image.size) > MAX_INPUT_SIDE:
                scale = MAX_INPUT_SIDE / max(image.size)
                resized = image.convert(
                    "RGBA" if image.has_transparency_data else "RGB"
                )
                resized = resized.resize(
                    (
                        max(1, round(image.width * scale)),
                        max(1, round(image.height * scale)),
                    ),
                    Image.Resampling.LANCZOS,
                )
                buffer = io.BytesIO()
                resized.save(buffer, format="PNG")
                data, fmt = buffer.getvalue(), "PNG"
    except (PIL.UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise ImageInputError(f"not a readable image: {name}") from exc
    return f"data:{_MIME[fmt]};base64,{base64.b64encode(data).decode('ascii')}"


def is_pearl(reference: str) -> bool:
    """Whether ``reference`` is the id of a pearl, with ``@2`` for a version."""
    return bool(_PEARL.fullmatch(reference.strip()))


def local_file(reference: Any) -> str:
    """The path that ``reference`` to an image names on this computer, else ""."""
    text = str(reference or "").strip()
    if not text or text.lower() == "latest" or is_pearl(text):
        return ""
    if text.startswith("file://"):
        return str(file_reference_path(text) or "")
    if text.startswith(("data:", "http://", "https://", "/api/sessions/")):
        return ""
    return text


async def pearl_picture(reference: str, context: Any) -> tuple[str, str]:
    """The ``data:`` URL and the content hash of an image pearl of the session."""
    agent = getattr(context, "agent", None)
    if agent is None:
        raise ImageInputError("the pearls of the session are not available here")
    pearl_id, _, number = reference.strip().partition("@")
    version = int(number.lstrip("v")) if number else None
    book = pearl_book(agent)
    kept = await book.version(pearl_id, version)
    if kept is None:
        raise ImageInputError(await book.missing(pearl_id, version))
    if kept.kind != "image":
        raise ImageInputError(f"{pearl_id} is a {kept.kind}, not an image")
    url = await asyncio.to_thread(data_url, kept.content, pearl_id)
    return url, hashlib.sha256(kept.content).hexdigest()


def last_images(messages: Iterable[Any], count: int) -> list[str]:
    """The recorded URLs of up to ``count`` conversation images, newest first.

    Looks through user messages and tool results.
    """
    found: list[str] = []
    for message in reversed(list(messages)):
        content = message.to_dict().get("content")
        for part in reversed(content if isinstance(content, list) else ()):
            if len(found) >= count:
                return found
            if url := _image_url(part):
                found.append(url)
    return found


def recent_image_references(
    messages: Iterable[Any],
    count: int,
    *,
    none_hint: str = "Pass referenced_image_paths or ask the user to attach them.",
) -> list[str]:
    """:func:`last_images`, all ``count`` of them; raises when there are fewer.

    ``none_hint`` ends the error raised when the conversation has no image.
    """
    found = last_images(messages, count)
    if len(found) == count:
        return found
    if not found:
        raise ImageInputError(
            f"the conversation holds no images to edit ({count} requested). {none_hint}"
        )
    raise ImageInputError(
        f"the conversation holds only {len(found)} image(s) ({count} requested). "
        f"Pass num_last_images_to_include of at most {len(found)}, or list the "
        "files in referenced_image_paths."
    )


def _image_url(part: Any) -> str | None:
    if not isinstance(part, dict) or part.get("type") != "image_url":
        return None
    image = part.get("image_url")
    url = image.get("url") if isinstance(image, dict) else image
    return url if isinstance(url, str) and url else None


def inline_url(url: str) -> str:
    """A recorded image URL as one that a service can read; raises when it is gone."""
    resolved = resolve_artifact_url(url)
    if resolved.startswith(("data:image/", "https://")):
        return resolved
    raise ImageInputError(f"an image could not be loaded: {url}")
