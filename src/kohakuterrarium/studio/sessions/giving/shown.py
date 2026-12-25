"""Which files a pearl or a session shows by their path (requires blocking for a session)."""

import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from markdown_it import MarkdownIt

from kohakuterrarium.llm.media.reference import written_path
from kohakuterrarium.session.pearls.read import every_pearl
from kohakuterrarium.session.store import SessionStore

SHOWS_PICTURES = ("page", "doc")
# Pictures that a page names as a whole path, as the page looks for them.
_NAMED = re.compile(
    r"[\"'(=]\s*([^\"'()<>\n]+?\.(?:png|jpe?g|gif|webp|svg|avif|bmp))(?=[\"')\s>])",
    re.IGNORECASE,
)
_SEEN = re.compile(r"file://[^\s\"'\\<>()]+")
_ELSEWHERE = re.compile(
    r"[\\/]{2}|#|/api(?:/|$)|(?![a-z]:[\\/])[a-z][a-z\d+.-]*:", re.I
)
_markdown = MarkdownIt()
# The files of this computer are among the pictures.
_markdown.validateLink = lambda _url: True


@dataclass(frozen=True)
class Shown:
    """A file by its path; ``written`` is how the text has it, empty if only data does."""

    path: str
    written: str = ""


def files_shown(kind: str, text: str, data: Any = None) -> list[Shown]:
    """The pictures that a pearl of ``kind`` shows, in their order."""
    match kind:
        case "doc":
            return _files(_in_markdown(text))
        case "page":
            named = [found[1].strip() for found in _NAMED.finditer(text)]
            said = "\n".join(f'"{one}"' for one in _texts(data))
            in_data = [found[1].strip() for found in _NAMED.finditer(said)]
            only = [Shown(one.path) for one in _files(in_data)]
            return [*_files(named), *only]
        case _:
            return []


def files_of_session(
    path: Path,
) -> tuple[dict[str, set[str]], list[tuple[str, dict[str, Any]]]]:
    """The paths that each creature of a session shows in what it said, and its pearls.

    Of these every version that may show pictures, with the name of its creature; what
    is in it is for :func:`files_shown`.
    """
    store = SessionStore.open_readonly(path, snapshot=True)
    try:
        said: dict[str, set[str]] = {}
        pearls = []
        for creature in store.load_meta().get("agents") or []:
            said[creature] = set()
            for event in store.get_events(creature):
                said[creature] |= _in_event(event)
            for pearl in every_pearl(store, creature):
                if (kind := pearl["kind"]) in SHOWS_PICTURES:
                    versions = pearl["versions"]
                    pearls += [(creature, one | {"kind": kind}) for one in versions]
        return said, pearls
    finally:
        store.close(update_status=False)


def _in_event(event: dict[str, Any]) -> set[str]:
    seen = {written_path(url) for url in _SEEN.findall(str(event))}
    if event.get("type") == "text_chunk":
        text = str(event.get("content") or "")
        seen |= {one.path for one in _files(_in_markdown(text))}
    return seen


def _in_markdown(text: str) -> Iterator[str]:
    if "![" not in text:
        return
    for block in _markdown.parse(text):
        for part in block.children or ():
            if part.type == "image":
                yield str(part.attrs.get("src") or "")


def _texts(data: Any) -> Iterator[str]:
    """Every text in what a page was given."""
    if isinstance(data, str):
        yield data
    elif isinstance(data, Mapping):
        for value in data.values():
            yield from _texts(value)
    elif isinstance(data, (list, tuple)):
        for value in data:
            yield from _texts(value)


def _files(names: Iterable[str]) -> list[Shown]:
    found = {}
    for name in names:
        on_disk = name.startswith("file://")
        path = written_path(name) if on_disk else unquote(name)
        if path and (on_disk or not _ELSEWHERE.match(path)):
            found[name] = Shown(path, name)
    return list(found.values())


__all__ = ["SHOWS_PICTURES", "Shown", "files_of_session", "files_shown"]
