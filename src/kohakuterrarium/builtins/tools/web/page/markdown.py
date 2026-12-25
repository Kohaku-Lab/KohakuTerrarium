"""The text of an HTML page as Markdown."""

import re
from dataclasses import dataclass

from kohakuterrarium.utils.deferred import deferred_module

html2text = deferred_module("html2text")
lxml_html = deferred_module("lxml.html")
trafilatura = deferred_module("trafilatura")

# A page with scripts and less text than this may draw the rest only in a browser.
ENOUGH_CHARS = 500
# The main content was missed when it is less than this part of what the page shows.
SHOWN_PART = 0.25

_WITH_SCRIPTS = re.compile(r"<script\b", re.IGNORECASE)


@dataclass(frozen=True)
class PageText:
    """The Markdown of a page, and whether a browser may show more of it."""

    text: str
    thin: bool = False


def page_text(html: str, shown: str = "") -> PageText:
    """The main content of ``html`` as Markdown.

    ``shown`` is what a browser showed; it stands in for main content that
    misses most of it, as in a long list.
    """
    text = _main_content(html)
    if len(text) < len(shown.strip()) * SHOWN_PART:
        text = shown.strip()
    thin = len(text) < ENOUGH_CHARS and bool(_WITH_SCRIPTS.search(html))
    return PageText(text, thin)


def whole_page(html: str) -> str:
    """Everything in ``html`` as Markdown, menus included."""
    converter = html2text.HTML2Text()
    converter.ignore_links = False
    converter.ignore_images = True
    converter.body_width = 0  # Preserve source line structure for model readability.
    return converter.handle(html).strip()


def _main_content(html: str) -> str:
    content = trafilatura.extract(
        _as_shown(html),
        output_format="markdown",
        include_links=True,
        include_images=False,
        include_tables=True,
    )
    return (content or "").strip()


def _as_shown(html: str) -> str:
    """``html`` as a browser holds it: rows in a table body, no text for other browsers."""
    try:
        page = lxml_html.document_fromstring(html)
    except ValueError:
        # an XML declaration with an encoding, or nothing at all
        return html
    for other in page.xpath("//noscript"):
        other.drop_tree()
    for table in page.xpath("//table[tr]"):
        body = table.makeelement("tbody")
        rows = table.xpath("./tr")
        rows[0].addprevious(body)
        body.extend(rows)
    return lxml_html.tostring(page, encoding="unicode")
