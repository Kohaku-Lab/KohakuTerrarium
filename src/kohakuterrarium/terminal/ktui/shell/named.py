"""Files that a message names with ``@path``: completing the word, finding it, and saying
where the file is."""

import json
from collections.abc import Iterable, Iterator
from pathlib import PurePath

from kohakuterrarium.core.incoming.pointing import POINTING_MIME
from kohakuterrarium.llm.message import FilePart
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.utils.wording.signs import signs_shown

MAX_SUGGESTIONS = 40


def completions(entries: Iterable[tuple[str, bool, str]], query: str) -> list[dict]:
    """The ``entries`` (name, whether a folder, size) of the folder that ``query`` names
    which complete it."""
    folder, _, stem = query.replace("\\", "/").rpartition("/")
    out = []
    for name, is_dir, size in entries:
        if name.startswith(".") and not stem.startswith("."):
            continue
        if stem and not name.lower().startswith(stem.lower()):
            continue
        rel = f"{folder}/{name}" if folder else name
        out.append(
            {
                "label": signs_shown(rel) + ("/" if is_dir else ""),
                "value": rel + ("/" if is_dir else ""),
                "detail": say("folder") if is_dir else size,
            }
        )
        if len(out) >= MAX_SUGGESTIONS:
            break
    return out


def file_words(text: str) -> Iterator[str]:
    """What the ``@path`` words in ``text`` name."""
    for word in text.split():
        if word.startswith("@") and (named := word[1:].rstrip(".,;:!?)")):
            yield named


def place_part(path: PurePath, root: PurePath) -> FilePart:
    """A content part that says where ``path`` is, relative to ``root`` when it is below."""
    place = path.relative_to(root) if path.is_relative_to(root) else path
    said = {"target": "file", "path": place.as_posix()}
    return FilePart(
        name=path.name,
        mime=POINTING_MIME,
        content=json.dumps(said, ensure_ascii=False),
        encoding="utf-8",
        is_inline=True,
    )
