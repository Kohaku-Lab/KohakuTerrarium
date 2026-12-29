"""Read text, images, PDFs, sounds and videos into tool-result content."""

import asyncio
import base64
import io
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TextIO

from kohakuterrarium.builtins.tools.files.binary import is_not_text, not_text
from kohakuterrarium.builtins.tools.files.missing import file_not_found, refused
from kohakuterrarium.builtins.tools.files.pdf import PdfNotReadError, read_pdf
from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.core.given.played.facts import recording_of
from kohakuterrarium.core.given.played.recording import NotPlayable, may_be_played
from kohakuterrarium.core.tools.output_size import beginning, output_size
from kohakuterrarium.llm.media.played import clock
from kohakuterrarium.llm.message import FilePart, ImagePart, TextPart
from kohakuterrarium.modules.tool.base import (
    MAX_DEFAULT_LINES,
    MAX_LINE_CHARS,
    BaseTool,
    ExecutionMode,
    ToolResult,
    resolve_tool_path,
)
from kohakuterrarium.modules.tool.media_policy import MediaPolicy
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.file.text.encoding import Encoding, read_with, shown
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.media_types import media_type

agent_sees = deferred("kohakuterrarium.core.given.unseen:agent_sees")
aiofiles = deferred_module("aiofiles")
PIL = deferred_module("PIL")
Image = deferred_module("PIL.Image")

logger = get_logger(__name__)

# Of the answer, room for the remark on how to go on.
_REMARK_BYTES = 300
MAX_IMAGE_BYTES = 20 * 1024 * 1024


@dataclass
class _Lines:
    """Some lines of a text file."""

    kept: list[str]
    total: int
    encoding: Encoding


def _lines_of(path: Path, start: int, stop: int) -> _Lines:
    """The lines ``start`` to ``stop`` of a file and how many it has (blocking).

    No more than those are kept, however large the file is.
    """

    def take(file: TextIO) -> tuple[list[str], int]:
        kept: list[str] = []
        total = 0
        for line in file:
            if start <= total < stop:
                kept.append(line)
            total += 1
        return kept, total

    (kept, total), encoding = read_with(path, take)
    return _Lines(kept, total, encoding)


def _page(lines: _Lines, first: int, limit: int, whole: bool) -> tuple[str, int]:
    """The numbered ``lines`` that fit, and how many those are.

    Very long lines are cut unless they are to be shown ``whole``.
    """
    rows: list[str] = []
    room = limit - min(_REMARK_BYTES, limit // 4)
    size = 0
    for number, line in enumerate(lines.kept, start=first):
        text = shown(line.rstrip("\n\r"))
        if len(text) > MAX_LINE_CHARS and not whole:
            text = (
                f"{text[:MAX_LINE_CHARS]} ... (the first {MAX_LINE_CHARS} of "
                f"{len(text)} characters; offset={number}, limit=1 shows all)"
            )
        row = f"{number}\t{text}"
        size += output_size(f"{row}\n", limit)
        if 0 < room < size:
            if rows:
                break
            row = beginning(row, room, limit)
            row += f" ... (cut here, {len(text)} characters; python can show the rest)"
        rows.append(row)
    return "\n".join(rows), len(rows)


def _remarks(lines: _Lines, first: int, count: int) -> str:
    """How to get the rest of the file, and its encoding when that is unusual."""
    said: list[str] = []
    after = first + count
    if not lines.total:
        said.append("The file is empty.")
    elif not count:
        said.append(f"The file has {lines.total} lines, none from line {first} on.")
    elif after <= lines.total:
        said.append(
            f"Showing lines {first}-{after - 1} of {lines.total}; "
            f"offset={after} goes on."
        )
    if not lines.encoding.usual:
        guess = ", as far as one can tell" if lines.encoding.guessed else ""
        said.append(
            f"The file is in {lines.encoding.label}{guess}; an edit keeps that."
        )
    return f"({' '.join(said)})" if said else ""


def _recording(path: Path, start: int, seconds: int) -> ToolResult | None:
    """A sound or a video from ``start`` on, as the part of a message that is played to
    the model; None for a file that is none (blocking)."""
    try:
        whole = recording_of(path).seconds
    except NotPlayable as e:
        logger.debug("Not a recording", file_path=str(path), error=str(e))
        return None
    if whole and start >= whole:
        return ToolResult(error=f"It is only {whole:.1f} s ({clock(whole)}) long.")
    part = FilePart(
        path=str(path),
        name=path.name,
        mime=media_type(path),
        start=start or None,
        seconds=seconds or None,
    )
    return ToolResult(output=[part], exit_code=0)


def _whole_number(given: Any, name: str) -> int:
    """What was given as the argument ``name``; 0 for nothing."""
    try:
        return max(int(given or 0), 0)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a whole number") from None


@register_builtin("read")
class ReadTool(BaseTool):
    """Read files with line ranges and multimodal handling where supported."""

    works = "there"
    changes_nothing = True
    needs_context = True
    path_arguments = {"path": "read"}
    media_policy = MediaPolicy(persist=True, pinned=False, inline_fallback=True)

    @property
    def tool_name(self) -> str:
        return "read"

    @property
    def description(self) -> str:
        return (
            "Read a file: numbered text, images, PDFs, sound, video. Use it to "
            "inspect any file, and before write or multi_edit. Not for notebooks - use "
            "notebook_read."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        """Read file contents."""
        context = kwargs.get("context")

        path = args.get("path", "")
        if not path:
            return ToolResult(error="No path provided")

        file_path = resolve_tool_path(path, context)

        if context and context.path_guard:
            msg = context.path_guard.check(str(file_path))
            if msg:
                return ToolResult(error=msg)

        if not file_path.exists():
            return ToolResult(error=await file_not_found(path, file_path, context))

        if _is_image_file(file_path):
            return await self._read_image(file_path, path)

        try:
            offset = _whole_number(args.get("offset"), "offset")
            limit = _whole_number(args.get("limit"), "limit")
        except ValueError as e:
            return ToolResult(error=str(e))

        # PDFs interpret the text-range arguments as first page and page count.
        if file_path.suffix.lower() == ".pdf":
            agent = context.agent if context and not context.subagent else None
            sees = agent is None or agent_sees(agent)
            try:
                return await read_pdf(
                    file_path,
                    path,
                    file_path.name,
                    first=offset,
                    count=limit,
                    room=self.output_limit,
                    sees=sees,
                    options=self.config.extra,
                )
            except PdfNotReadError as e:
                return ToolResult(error=str(e))

        if not file_path.is_file():
            return ToolResult(error=f"Not a file: {path}")

        if may_be_played(file_path):
            played = await asyncio.to_thread(_recording, file_path, offset, limit)
            if played is not None:
                return played

        if is_not_text(file_path):
            return ToolResult(error=not_text(file_path))

        first = max(offset, 1)
        most = self.output_limit
        if "max_output_bytes" in self.config.extra:
            most = int(self.config.extra["max_output_bytes"])
        try:
            # Taken before reading: a change meanwhile then counts as not read.
            mtime_ns = os.stat(file_path).st_mtime_ns
            stop = first - 1 + (limit or MAX_DEFAULT_LINES)
            lines = await asyncio.to_thread(_lines_of, file_path, first - 1, stop)
            page, count = _page(lines, first, most, limit == 1)
            remarks = _remarks(lines, first, count)
            output = "\n\n".join(part for part in (page, remarks) if part)

            logger.debug("File read", file_path=str(file_path), lines_read=count)

            # Write/edit guards require the timestamp and whether the read was partial.
            if context and context.file_read_state:
                partial = first > 1 or limit > 0
                context.file_read_state.record_read(
                    str(file_path), mtime_ns, partial, time.time()
                )

            return ToolResult(output=output, exit_code=0)

        except OSError as e:
            return ToolResult(error=refused(path, e))
        except Exception as e:
            logger.error("Read failed", error=str(e))
            return ToolResult(error=str(e))

    async def _read_image(self, file_path: Path, original_path: str) -> ToolResult:
        """Validate an image and return provider-compatible multimodal content."""
        file_size = file_path.stat().st_size

        if file_size > MAX_IMAGE_BYTES:
            return ToolResult(
                error=f"Image too large ({file_size // 1024}KB). "
                f"Max: {MAX_IMAGE_BYTES // (1024 * 1024)}MB."
            )

        suffix = file_path.suffix.lower()
        if suffix not in _IMAGE_MIME:
            return ToolResult(
                error=(
                    f"Unsupported image format {suffix!r}. "
                    f"Supported: {', '.join(sorted(_IMAGE_MIME))}."
                )
            )

        try:
            async with aiofiles.open(file_path, "rb") as f:
                data = await f.read()
        except Exception as e:
            return ToolResult(error=f"Failed to read image: {e}")

        # Header verification alone misses damaged pixel data; a fresh handle is
        # required because Pillow invalidates the image after ``verify()``.
        verified_format = _verify_image(data)
        if verified_format is None:
            return ToolResult(
                error=(
                    f"File {original_path} is not a valid image, or its format "
                    f"is unsupported (need PNG / JPEG / WEBP / GIF)."
                )
            )
        mime = _PIL_FORMAT_TO_MIME.get(verified_format)
        if mime is None:
            return ToolResult(
                error=(
                    f"Image decoded as {verified_format!r}, which is not in the "
                    f"supported set (PNG / JPEG / WEBP / GIF)."
                )
            )

        logger.info(
            "Image read",
            file_path=str(file_path),
            size_kb=len(data) // 1024,
            mime=mime,
        )

        return ToolResult(
            output=[
                TextPart(
                    text=f"Image: {original_path} ({len(data) // 1024}KB, {mime})"
                ),
                ImagePart(
                    url=f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}",
                    detail="auto",
                    source_type="file",
                    source_name=file_path.name,
                ),
            ],
            exit_code=0,
        )


# The only image formats the supported LLM providers (OpenAI Responses,
# Codex, Anthropic, Gemini) reliably accept. Anything else either gets
# rejected at the provider boundary or silently degraded — restricting
# here keeps the failure mode local and actionable.
_IMAGE_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
}

# Image extensions that are still recognized as images by the dispatcher
# (so they don't fall through to the binary-file guard) but rejected
# with a clear "unsupported" message in ``_read_image``.
_UNSUPPORTED_IMAGE_EXTENSIONS = frozenset(
    {
        ".bmp",
        ".tiff",
        ".tif",
        ".ico",
        ".heif",
        ".heic",
        ".avif",
    }
)

_PIL_FORMAT_TO_MIME = {
    "PNG": "image/png",
    "JPEG": "image/jpeg",
    "GIF": "image/gif",
    "WEBP": "image/webp",
}


def _verify_image(data: bytes) -> str | None:
    """Return Pillow's format name when the complete image decodes cleanly."""
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
        # ``verify()`` leaves the image unusable; reopen for load().
        with Image.open(io.BytesIO(data)) as img:
            fmt = img.format
            img.load()
        return fmt
    except (PIL.UnidentifiedImageError, OSError, ValueError, SyntaxError) as e:
        logger.debug("Image verification failed", error=str(e))
        return None


def _is_image_file(path: Path) -> bool:
    """Route recognized image extensions through image-specific diagnostics."""
    suffix = path.suffix.lower()
    return suffix in _IMAGE_MIME or suffix in _UNSUPPORTED_IMAGE_EXTENSIONS
