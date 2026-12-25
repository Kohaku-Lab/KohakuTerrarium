"""The text of a PDF that the browser shows, page by page, as a snapshot tree."""

import base64
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from urllib.request import url2pathname

from kohakuterrarium.browser.page.snapshot import Node, normalize
from kohakuterrarium.utils.pdf.text import page_parts

PDF_TYPE = "application/pdf"
TYPE_JS = "() => document.contentType"
FETCH_JS = """async () => {
  const answer = await fetch(location.href, {cache: "force-cache"});
  const bytes = new Uint8Array(await answer.arrayBuffer());
  let text = "";
  for (let i = 0; i < bytes.length; i += 32768) {
    text += String.fromCharCode(...bytes.subarray(i, i + 32768));
  }
  return btoa(text);
}"""
PDF_NOTE = (
    "This is a PDF. The address with #page=2 at its end opens at page 2, for reading and "
    'for a screenshot; browser_snapshot with query="Page 2 of" reads a page too.'
)
NO_PDF_TEXT = (
    "This is a PDF whose text could not be read; a screenshot shows it, and #page=2 "
    "at the end of the address goes to a page."
)
_NOTHING = "(a picture without text)"
_PAGE_IN_URL = re.compile(r"[#&]page=(\d+)")


def page_query(url: str) -> str:
    """What finds the page that ``url`` opens a PDF at; ``""`` when it names none."""
    found = _PAGE_IN_URL.search(url)
    return f"Page {found[1]} of " if found else ""


def local_pdf(url: str) -> str | None:
    """The file of this computer at ``url`` as base64, which no script may fetch.

    ``None`` when ``url`` is an address of the web or the file cannot be read.
    """
    parts = urlsplit(url)
    if parts.scheme != "file":
        return None
    try:
        return base64.b64encode(Path(url2pathname(parts.path)).read_bytes()).decode()
    except (OSError, ValueError):
        return None


def pdf_nodes(encoded: Any) -> list[Node]:
    """The pages of a PDF given as base64, each a region; empty when it cannot be read."""
    try:
        # slow to load, and not there on every system
        import pymupdf

        with pymupdf.open(stream=base64.b64decode(encoded), filetype="pdf") as document:
            count = len(document)
            pages = [
                Node(
                    kind="element",
                    role="region",
                    name=f"Page {number} of {count}",
                    children=_paragraphs(page),
                )
                for number, page in enumerate(document, 1)
            ]
    except (ImportError, RuntimeError, TypeError, ValueError):
        return []
    noun = "page" if count == 1 else "pages"
    name = f"PDF, {count} {noun}"
    return [Node(kind="element", role="document", name=name, children=pages)]


def _paragraphs(page: Any) -> list[Node]:
    blocks = [
        text
        for part in page_parts(page)
        for text in (part.split("\n") if part.startswith("| ") else [part])
    ]
    said = [text for text in map(normalize, blocks) if text] or [_NOTHING]
    return [Node(kind="text", role="text", value=text) for text in said]
