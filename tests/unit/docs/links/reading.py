"""Read the links and heading anchors of Markdown files, by GitHub's rules."""

import re
import subprocess
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import PurePosixPath

from markdown_it import MarkdownIt
from markdown_it.token import Token

from tests.unit.cli.documented.reading import ROOT

_HREF = re.compile(r"""\b(?:href|src|srcset)\s*=\s*["']([^"']+)""")
_ID = re.compile(r"""\b(?:id|name)\s*=\s*["']([^"']+)""")
_FRONT_MATTER = re.compile(r"\A---\n.*?\n---\n", re.DOTALL)

_MARKDOWN = MarkdownIt("commonmark").enable("table")
# Targets stay as they are written; the default percent-encodes them.
_MARKDOWN.normalizeLink = lambda url: url


@dataclass(frozen=True)
class Link:
    """One link or image as written, and the line it stands on."""

    line: int
    target: str
    image: bool


@dataclass
class Page:
    """The links of a Markdown file and the anchors that others can name.

    ``headings`` are the anchors of the headings alone; ``anchors`` holds the
    ids written into HTML as well.
    """

    links: list[Link] = field(default_factory=list)
    anchors: set[str] = field(default_factory=set)
    headings: set[str] = field(default_factory=set)


@lru_cache(maxsize=1)
def repository() -> frozenset[str]:
    """Files git knows or would add, and their folders, as POSIX paths."""
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        check=True,
    )
    files = {name for name in listed.stdout.decode("utf-8").split("\0") if name}
    folders = {str(parent) for name in files for parent in PurePosixPath(name).parents}
    return frozenset(files | folders)


def documents() -> list[str]:
    """READMEs of the root and of ``src/``, and all Markdown of docs and examples."""
    return sorted(
        name
        for name in repository()
        if name.endswith(".md")
        and (
            name.startswith(("docs/", "examples/"))
            or re.fullmatch(r"README[^/]*|src/.*/README\.md", name)
        )
    )


def slug(heading: str) -> str:
    """The anchor GitHub gives a heading."""
    kept = (
        char
        for char in heading.strip().lower()
        if char in " -" or unicodedata.category(char)[0] in "LMN" or char == "_"
    )
    return "".join(kept).replace(" ", "-")


def _targets(token: Token) -> list[tuple[str, bool]]:
    if token.type == "link_open":
        return [(str(token.attrs["href"]), False)]
    if token.type == "image":
        return [(str(token.attrs["src"]), True)]
    if token.type in ("html_block", "html_inline"):
        image = token.content.lstrip().startswith("<img")
        return [(target, image) for target in _HREF.findall(token.content)]
    return []


def read(text: str) -> Page:
    """The links and anchors of a Markdown text."""
    text = _FRONT_MATTER.sub(lambda m: "\n" * m[0].count("\n"), text)
    starts = [0, *(m.end() for m in re.finditer("\n", text)), len(text)]
    page = Page()
    tokens = _MARKDOWN.parse(text)
    for index, block in enumerate(tokens):
        at, end = (starts[line] for line in block.map or (0, 0))
        for token in (block, *(block.children or ())):
            if token.type in ("html_block", "html_inline"):
                page.anchors.update(_ID.findall(token.content))
            for target, image in _targets(token):
                found = text.find(target, at, end)
                line = text.count("\n", 0, max(at, found)) + 1
                page.links.append(Link(line, target, image))
                at = found + len(target) if found >= 0 else at
        if block.type == "heading_open":
            words = tokens[index + 1].children or ()
            plain = (w.content for w in words if w.type in ("text", "code_inline"))
            base = anchor = slug("".join(plain))
            repeat = 0
            while anchor in page.anchors:
                repeat += 1
                anchor = f"{base}-{repeat}"
            page.anchors.add(anchor)
            page.headings.add(anchor)
    return page


@lru_cache(maxsize=None)
def page_of(name: str) -> Page:
    """The links and anchors of a file of the repository."""
    return read((ROOT / name).read_text(encoding="utf-8"))
