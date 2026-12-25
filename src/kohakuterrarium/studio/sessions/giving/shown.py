"""Which files a pearl or a session shows by their path (requires blocking for a session)."""

import json
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from kohakuterrarium.llm.media.reference import written_path
from kohakuterrarium.session.pearls.read import shown_pearls
from kohakuterrarium.session.pearls.record import PICTURES
from kohakuterrarium.session.store import SessionStore

_MARKDOWN = re.compile(r"!\[[^\]\n]*\]\(\s*(?:<([^>\n]+)>|([^)\s]+))")
_REFERENCE = re.compile(r"^ {0,3}\[[^\]\n]+\]:\s*(?:<([^>\n]+)>|(\S+))", re.MULTILINE)
# Pictures that a page names as a whole path, as the page looks for them.
_NAMED = re.compile(
    r"[\"'(=]\s*([^\"'()<>\n]+?\.(?:png|jpe?g|gif|webp|svg|avif|bmp))(?=[\"')\s>])",
    re.IGNORECASE,
)
_SEEN = re.compile(r"file://[^\s\"'\\<>()]+")
_ELSEWHERE = re.compile(
    r"[\\/]{2}|#|/api(?:/|$)|(?![a-z]:[\\/])[a-z][a-z\d+.-]*:", re.I
)


def files_shown(kind: str, text: str, data: Any = None) -> set[str]:
    """The paths of the pictures that a pearl of ``kind`` shows."""
    match kind:
        case "doc":
            return _paths(_in_markdown(text))
        case "page":
            said = f"{text}\n{json.dumps(data, ensure_ascii=False)}"
            return _paths(found[1] for found in _NAMED.finditer(said))
        case _:
            return set()


def files_of_session(
    path: Path,
) -> tuple[dict[str, set[str]], list[tuple[str, dict[str, Any]]]]:
    """The paths each creature of a session shows, and the newest versions of its pearls.

    A version goes with the name of its creature; what is in it is for
    :func:`files_shown`.
    """
    store = SessionStore.open_readonly(path, snapshot=True)
    try:
        said: dict[str, set[str]] = {}
        newest = []
        for creature in store.load_meta().get("agents") or []:
            said[creature] = set()
            for event in store.get_events(creature):
                said[creature] |= _in_event(event)
            for pearl in shown_pearls(store, creature):
                if pearl["kind"] not in PICTURES:
                    version = pearl["versions"][-1]
                    newest.append((creature, version | {"kind": pearl["kind"]}))
        return said, newest
    finally:
        store.close(update_status=False)


def _in_event(event: dict[str, Any]) -> set[str]:
    seen = {written_path(url) for url in _SEEN.findall(str(event))}
    if event.get("type") == "text_chunk":
        seen |= _paths(_in_markdown(str(event.get("content") or "")))
    return seen


def _in_markdown(text: str) -> Iterable[str]:
    for pattern in (_MARKDOWN, _REFERENCE):
        for found in pattern.finditer(text):
            yield found[1] or found[2]


def _paths(names: Iterable[str]) -> set[str]:
    found = set()
    for name in names:
        name = name.strip()
        if name.startswith("file://"):
            found.add(written_path(name))
        elif name and not _ELSEWHERE.match(name):
            found.add(unquote(name))
    return found


__all__ = ["files_of_session", "files_shown"]
