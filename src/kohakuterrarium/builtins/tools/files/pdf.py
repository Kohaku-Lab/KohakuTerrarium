"""The pages of a PDF, each as its text and a picture, for a tool's answer."""

import asyncio
import base64
import io
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.core.conversation.text_size import closer_tokens
from kohakuterrarium.core.tools.output_size import output_size
from kohakuterrarium.errors import KTError
from kohakuterrarium.llm.message import ImagePart, TextPart
from kohakuterrarium.llm.room import PICTURE_TOKENS, current_room
from kohakuterrarium.modules.tool.base import ToolResult
from kohakuterrarium.modules.tool.media_policy import MediaPolicy
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.pdf.text import page_text
from kohakuterrarium.utils.platform.cpp_runtime import missing_cpp_runtime

Image = deferred_module("PIL.Image")
ImageChops = deferred_module("PIL.ImageChops")

logger = get_logger(__name__)

_PAGE_HEAD_BYTES = 40
_PAGE_FORMATS = frozenset({"auto", "png", "jpeg"})


class PdfNotReadError(KTError, RuntimeError):
    """This computer cannot open the PDF, or it is none."""


class _PagesThatFit:
    """Counts the pages of a PDF, a text and a picture each, for a small context."""

    def __init__(self, limit: int, sees: bool) -> None:
        self._limit = limit
        self._of_picture = PICTURE_TOKENS if sees else 0
        self._most = current_room().result
        self._words = self._tokens = 0.0

    def take(self, text: str) -> bool:
        """Whether there is room for one more page with ``text``."""
        self._words += output_size(text, self._limit) + _PAGE_HEAD_BYTES
        self._tokens += closer_tokens(text) + self._of_picture
        return not self._most or (
            self._words <= self._limit and self._tokens <= self._most
        )


async def read_pdf(
    source: Path | bytes,
    shown: str,
    name: str,
    *,
    first: int,
    count: int,
    room: int,
    sees: bool,
    options: Mapping[str, Any],
    begins: bool = False,
) -> ToolResult:
    """The pages from ``first`` (1 for the first) on, ``count`` of them or 0 for all.

    ``shown`` is where it lies, ``room`` what the answer may hold, ``sees`` whether the
    model gets the pictures. A long one of which no pages were chosen is refused, or
    with ``begins`` read from its beginning. Raises :class:`PdfNotReadError`.
    """
    try:
        import pymupdf
    except ModuleNotFoundError:
        raise PdfNotReadError(
            "PDF reading requires pymupdf. Install with: pip install pymupdf"
        ) from None
    except ImportError as error:
        why = missing_cpp_runtime() or str(error)
        raise PdfNotReadError(f"PDF reading does not work here. {why}") from None

    try:
        if isinstance(source, bytes):
            doc = pymupdf.open(stream=source, filetype="pdf")
        else:
            doc = pymupdf.open(source)
    except Exception as e:
        raise PdfNotReadError(f"Failed to open PDF: {e}") from e

    total_pages = len(doc)
    if total_pages == 0:
        doc.close()
        return ToolResult(output="Empty PDF (0 pages).", exit_code=0)

    # Apply offset/limit as page range
    start = max(first, 1) - 1
    if start >= total_pages:
        doc.close()
        return ToolResult(error=f"The PDF has only {total_pages} pages.")
    end = total_pages
    if count > 0:
        end = min(start + count, total_pages)

    # Refuse unbounded large PDFs before they inflate multimodal context.
    warn_threshold = int(options.get("pdf_page_warn", 20))
    if first == 0 and count == 0 and total_pages > warn_threshold and not begins:
        doc.close()
        return ToolResult(
            error=f"This PDF has {total_pages} pages, a lot to read at once. "
            f"Pick some: offset=1, limit={warn_threshold} reads pages "
            f"1-{warn_threshold}; offset=1, limit={total_pages} reads all."
        )

    if begins and count == 0:
        end = min(end, start + warn_threshold)

    parts: list[TextPart | ImagePart] = []
    text_sections: list[str] = []

    dpi = int(options.get("pdf_dpi", 100))
    image_format = str(options.get("pdf_image_format", "auto")).lower()
    if image_format not in _PAGE_FORMATS:
        doc.close()
        return ToolResult(
            error=f"pdf_image_format must be one of {sorted(_PAGE_FORMATS)}"
        )
    jpeg_quality = int(options.get("pdf_jpeg_quality", 75))
    zoom = dpi / 72
    mat = pymupdf.Matrix(zoom, zoom)

    fits = _PagesThatFit(room, sees)
    for page_num in range(start, end):
        page = doc[page_num]
        said = page_text(page)
        if not fits.take(said) and page_num > start:
            end = page_num
            break
        text_sections.append(f"\n--- Page {page_num + 1}/{total_pages} ---\n")
        if said:
            text_sections.append(said)
        await asyncio.sleep(0)

        try:
            pix = page.get_pixmap(matrix=mat, alpha=False)
            img_data, mime = encode_page(
                pix.width, pix.height, pix.samples, image_format, jpeg_quality
            )
            b64 = base64.b64encode(img_data).decode("ascii")
            parts.append(
                ImagePart(
                    url=f"data:{mime};base64,{b64}",
                    detail="auto",
                    source_type="pdf_page",
                    source_name=f"{name} p{page_num + 1}",
                )
            )
        except Exception as e:
            logger.warning(
                "PDF page render failed, text still available",
                error=str(e),
                exc_info=True,
            )

    doc.close()

    text_content = "\n".join(text_sections)
    if not text_content.strip():
        text_content = "(No extractable text — check the page images below.)"

    header = f"PDF: {shown} ({total_pages} pages"
    if first > 0 or count > 0 or end < total_pages:
        header += f", showing pages {start + 1}-{end}"
    if end < total_pages:
        header += f"; offset={end + 1} goes on"
    header += ")\n"

    parts.insert(0, TextPart(text=header + text_content))

    logger.info(
        "PDF read",
        file=name,
        pages=f"{start + 1}-{end}",
        total=total_pages,
        rendered=len(parts) - 1,
    )

    # Rendered pages exist nowhere else, so they are persisted like any
    # generated image; they still fold away with the tool block.
    return ToolResult(
        output=parts,
        exit_code=0,
        metadata={"media_policy": MediaPolicy(persist=True, pinned=False).to_dict()},
    )


def encode_page(
    width: int, height: int, samples: bytes, image_format: str, jpeg_quality: int
) -> tuple[bytes, str]:
    """Encode an RGB page render; ``auto`` keeps the smaller of PNG and JPEG.

    A page whose pixels are all neutral gray is encoded as one channel.
    """
    image = Image.frombytes("RGB", (width, height), samples)
    red, green, blue = image.split()
    if (
        ImageChops.difference(red, green).getbbox() is None
        and ImageChops.difference(green, blue).getbbox() is None
    ):
        image = red
    candidates: list[tuple[bytes, str]] = []
    if image_format in ("auto", "png"):
        stream = io.BytesIO()
        image.save(stream, "PNG", optimize=True)
        candidates.append((stream.getvalue(), "image/png"))
    if image_format in ("auto", "jpeg"):
        stream = io.BytesIO()
        image.save(stream, "JPEG", quality=jpeg_quality, optimize=True)
        candidates.append((stream.getvalue(), "image/jpeg"))
    return min(candidates, key=lambda candidate: len(candidate[0]))


__all__ = ["PdfNotReadError", "encode_page", "read_pdf"]
