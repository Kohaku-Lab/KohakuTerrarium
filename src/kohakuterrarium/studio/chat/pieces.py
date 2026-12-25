"""Cut a long text into messages an app accepts."""

import re
from dataclasses import replace
from pathlib import Path

from kohakuterrarium.modules.chat_app.abilities import FILES
from kohakuterrarium.modules.chat_app.base import ChatApp, Outgoing
from kohakuterrarium.utils.page_links import links_as_words

# A text longer than this many messages is sent as its beginning and a file.
LONGEST = 5
# For the end of a code block that goes on in the next message.
_FENCE_ROOM = 10
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


def outgoing(
    app: ChatApp,
    text: str,
    *,
    speaker: str = "",
    files: list[str] | None = None,
    quiet: bool = False,
    reply_to: str = "",
    last: str = "",
    last_at: float = 0,
    whole: Path | None = None,
    begun: str = "",
) -> list[Outgoing]:
    """The messages for ``text``; the files come with the last one.

    The first one answers the message ``reply_to``. An app without files gets their names.
    ``last`` and ``last_at`` are those of :class:`Outgoing`.

    ``whole`` is where a text that is too long is written, to be sent as a file.
    ``begun`` is shown there already: a first message that begins with it is not cut
    before its end.
    """
    attached, missing = [], []
    for name in files or []:
        path = Path(name)
        if not path.is_file():
            missing.append(f"📎 {path.name} ✗")
        elif FILES not in app.can:
            missing.append(f"📎 {path.name} [→ KT]")
        elif path.stat().st_size > app.file_limit:
            megabytes = app.file_limit // (1024 * 1024)
            missing.append(f"📎 {path.name} (> {megabytes} MB): {path}")
        else:
            attached.append(path)
    text = "\n".join([links_as_words(text), *missing]).strip()
    parts = split_text(text, app.text_limit, begun)
    if len(parts) > LONGEST and whole is not None and FILES in app.can:
        whole.parent.mkdir(parents=True, exist_ok=True)
        whole.write_text(text, encoding="utf-8")
        parts, attached = parts[:1], [whole, *attached]
    loads = _loads(app, attached)
    # The last text and the first files are one message where that is possible.
    caption = app.text_limit if app.caption_limit is None else app.caption_limit
    together = bool(parts) and len(parts[-1]) <= caption
    texts = [*parts, *[""] * max(len(loads) - together, 0)]
    files_of = [()] * (len(texts) - len(loads)) + loads
    messages = [
        Outgoing(
            text=text,
            speaker=speaker,
            files=load,
            quiet=quiet or number < len(texts),
            last=last,
            last_at=last_at,
        )
        for number, (text, load) in enumerate(zip(texts, files_of, strict=True), 1)
    ]
    if messages and reply_to:
        messages[0] = replace(messages[0], reply_to=reply_to)
    return messages


def _loads(app: ChatApp, files: list[Path]) -> list[tuple[Path, ...]]:
    """The files of each message, as many together as the app takes."""
    loads: list[tuple[Path, ...]] = []
    room = 0
    for path in files:
        size = path.stat().st_size
        if not loads or len(loads[-1]) >= app.files_limit or size > room:
            loads, room = [*loads, ()], app.upload_limit
        loads[-1] = (*loads[-1], path)
        room -= size
    return loads


def split_text(text: str, limit: int, begun: str = "") -> list[str]:
    """Parts of at most ``limit`` characters, cut between paragraphs where possible.

    A code block that is too long is closed in one part and opened again in the next.
    The first part holds all of ``begun`` when the text begins with it.
    """
    text = text.strip()
    parts: list[str] = []
    if begun and len(text) > limit and text.startswith(begun):
        first, text = _cut_behind(text, len(begun), limit)
        parts.append(first)
    current = ""
    for block in _blocks(text):
        if len((current + block).strip()) <= limit:
            current += block
            continue
        parts.append(current)
        *full, current = _cut_block(block, limit)
        parts += full
    return [part.strip("\n") for part in [*parts, current] if part.strip()]


def _cut_behind(text: str, begun: int, limit: int) -> tuple[str, str]:
    """A first part with at least ``begun`` characters of ``text``, and the rest."""
    room = text[begun : limit - _FENCE_ROOM]
    found = (room.rfind(mark) for mark in ("\n\n", "\n", " "))
    at = begun + next((one for one in found if one >= 0), len(room))
    first, rest = text[:at], text[at:].removeprefix(" ").lstrip("\n")
    opening = ""
    for line in first.splitlines():
        mark = _FENCE.match(line)
        if opening and _closes(line, _FENCE.match(opening).group(1)):
            opening = ""
        elif mark and not opening:
            opening = line
    if not opening:
        return first, rest
    return f"{first.rstrip()}\n{_FENCE.match(opening).group(1)}", f"{opening}\n{rest}"


def _blocks(text: str) -> list[str]:
    """Paragraphs and code blocks, each with the line ends that follow it."""
    blocks, lines, fence = [], [], ""
    for line in text.splitlines(keepends=True):
        mark = _FENCE.match(line)
        if fence:
            lines.append(line)
            if mark and _closes(line, fence):
                blocks, lines, fence = [*blocks, "".join(lines)], [], ""
            continue
        if mark:
            blocks, lines, fence = [*blocks, "".join(lines)], [], mark.group(1)
        lines.append(line)
        if not line.strip():
            blocks, lines = [*blocks, "".join(lines)], []
    return [block for block in [*blocks, "".join(lines)] if block]


def _closes(line: str, fence: str) -> bool:
    mark = line.strip()
    return mark.startswith(fence) and not mark.strip(fence[0])


def _cut_block(block: str, limit: int) -> list[str]:
    """One block in parts, cut between lines, else between words."""
    if len(block.strip()) <= limit:
        return [block]
    mark = _FENCE.match(block)
    lines = block.splitlines(keepends=True)
    opening = closing = ""
    if mark and len(lines[0]) < limit // 4:
        opening, closing = lines[0], mark.group(1)
        lines = lines[1:]
        if lines and _closes(lines[-1], closing):
            lines = lines[:-1]
    room = limit - len(opening) - len(closing) - 1
    parts, current = [], ""
    for line in lines:
        while len(current) + len(line.rstrip("\n")) > room:
            if current.strip():
                parts, current = [*parts, current], ""
                continue
            space = line.rfind(" ", room // 2, room)
            at = space + 1 if space > 0 else room
            parts, line = [*parts, line[:at]], line[at:]
        current += line
    parts.append(current)
    if not closing:
        return parts
    return [f"{opening}{part.rstrip()}\n{closing}\n" for part in parts if part.strip()]


__all__ = ["LONGEST", "outgoing", "split_text"]
