"""The text of an HTML page as Markdown."""

import re
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.utils.deferred import deferred_module

html2text = deferred_module("html2text")
lxml_etree = deferred_module("lxml.etree")
lxml_html = deferred_module("lxml.html")
trafilatura = deferred_module("trafilatura")

# A page with scripts and less text than this may draw the rest only in a browser.
ENOUGH_CHARS = 500
# The main content was missed when it is less than this part of what the page shows.
SHOWN_PART = 0.25

_WITH_SCRIPTS = re.compile(r"<script\b", re.IGNORECASE)


@dataclass(frozen=True)
class PageText:
    """The Markdown of a page, whether a browser may show more of it, and the links of
    the page that are not in the text, as Markdown too."""

    text: str
    thin: bool = False
    links: tuple[str, ...] = ()


def page_text(html: str, shown: str = "", url: str = "") -> PageText:
    """The main content of ``html`` as Markdown, its links as whole addresses.

    ``shown`` is what a browser showed; it stands in for main content that
    misses most of it, as in a long list. ``url`` is where the page lies.
    """
    page = _as_shown(html, url)
    text = _main_content(html if page is None else _written(page))
    if len(text) < len(shown.strip()) * SHOWN_PART:
        text = shown.strip()
    thin = len(text) < ENOUGH_CHARS and bool(_WITH_SCRIPTS.search(html))
    if page is None:
        return PageText(text, thin)
    if _lost_links(page, text):
        text = _whole(page)
    return PageText(text, thin, _other_links(page, text))


def whole_page(html: str, url: str = "") -> str:
    """Everything in ``html`` as Markdown, menus included."""
    page = _as_shown(html, url)
    return _marked_down(html) if page is None else _whole(page)


def _whole(page: Any) -> str:
    title = _words(page.findtext(".//title") or "")
    for unseen in page.xpath("//title|//style|//script"):
        unseen.drop_tree()
    # A page without a head of its own has the beginning of its body there.
    text = _marked_down("".join(_written(one) for part in page for one in part))
    return text if not title or title in text else f"{title}\n\n{text}"


def _marked_down(html: str) -> str:
    converter = html2text.HTML2Text()
    converter.ignore_links = False
    converter.ignore_images = True
    converter.body_width = 0  # Preserve source line structure for model readability.
    return converter.handle(html).strip()


def _words(text: str) -> str:
    return " ".join(text.split())


def _lost_links(page: Any, text: str) -> bool:
    """Whether ``text`` has the words of links and none of their addresses."""
    if "](" in text or not text:
        return False
    lines = {_words(line) for line in text.splitlines()}
    whole = _words(text)
    seen = set()
    for link in page.xpath("//a[@href]"):
        words, parent = _words(link.text_content()), link.getparent()
        if not words:
            continue
        if words in lines:
            return True
        if parent in seen:
            continue
        seen.add(parent)
        around = _words(parent.text_content())
        if len(around) > len(words) and around in whole:
            return True
    return False


def _other_links(page: Any, text: str) -> tuple[str, ...]:
    """The links to other pages whose address ``text`` does not have."""
    found: dict[str, str] = {}
    for link in page.iter("a"):
        address, words = link.get("href") or "", _words(link.text_content())
        if words and address.startswith(("http://", "https://")):
            there = any(f"]({address}{end}" in text for end in (")", " "))
            if address not in found and not there:
                found[address] = f"- [{words}]({address})"
    return tuple(found.values())


def _main_content(html: str) -> str:
    content = trafilatura.extract(
        html,
        output_format="markdown",
        include_links=True,
        include_images=False,
        include_tables=True,
    )
    return (content or "").strip()


def _written(page: Any) -> str:
    return lxml_html.tostring(page, encoding="unicode")


def _as_shown(html: str, url: str) -> Any:
    """``html`` as a browser holds it: rows in a table body, no text for other browsers,
    whole addresses, no link to a place in the page itself or to a script. None for what
    is not read as a page."""
    try:
        page = lxml_html.document_fromstring(html)
    except (ValueError, lxml_etree.ParserError):
        # an XML declaration with an encoding, or nothing at all
        return None
    for link in page.xpath("//a[@href]"):
        if link.get("href").strip().lower().startswith(("#", "javascript:")):
            del link.attrib["href"]
    if url:
        page.make_links_absolute(url, handle_failures="ignore")
    for other in page.xpath("//noscript"):
        other.drop_tree()
    for table in page.xpath("//table[tr]"):
        body = table.makeelement("tbody")
        rows = table.xpath("./tr")
        rows[0].addprevious(body)
        body.extend(rows)
    return page


__all__ = ["PageText", "page_text", "whole_page"]
