"""Built-in bodies for file tool calls, as the web's tool bodies: ``edit`` and ``multi_edit``
show their change as a diff (+ / − lines with numbers), ``write`` the written file as added
lines, ``send_channel`` and ``group_send`` the message. Any other tool keeps its output box.
Built from the call's arguments, so a resumed session shows the same diffs. Pictures (an image a reply or a tool produced, an attached one)
are drawn in half blocks."""

import base64
import binascii
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from kohakutui.ui import Cell, Component, Diff, Image, Stack, Text
from rich.cells import cell_len

from kohakuterrarium.terminal.ktui.asked.answer import told
from kohakuterrarium.terminal.ktui.view.calls.change import compared, counts
from kohakuterrarium.terminal.ktui.format import one_line, result_summary
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.llm.message import FilePart
from kohakuterrarium.llm.media.reference import (
    artifact_reference,
    file_reference_path,
    session_media_path,
    written_path,
)
from kohakuterrarium.utils.wording.signs import signs_shown

DIFF_LINES = 80
# tools whose result is the message they sent
SENDS = ("send_channel", "group_send")
# how a canvas call names the version it kept
_VERSION = re.compile(r"\w+ \S+ (is now )?version \d")


@dataclass
class MediaPlace:
    """Where a conversation's media live: its session file (artifact URLs such as
    ``/api/sessions/<name>/artifacts/...`` are files beside it) and, attached to a server, the
    server's address (artifacts not on this machine open from there). Files that ``speaker``
    of ``conversation`` names by a path are on another machine when ``elsewhere``, or
    when ``works_at`` tells of a place."""

    session_path: str | None = None
    server: str | None = None
    conversation: str = ""
    speaker: str = ""
    elsewhere: bool = False
    works_at: Callable[[], Any] = lambda: None

    @property
    def is_away(self) -> bool:
        """Whether a path that the creature names is none of this computer."""
        return self.elsewhere or self.works_at() is not None


def tool_body(
    name: str, args: Any, output: str, place: MediaPlace | None = None
) -> Component | None:
    """The body for a finished call of ``name``, or None for the plain output box;
    ``place`` tells whether its files are on this computer."""
    if not isinstance(args, dict):
        return None
    path = str(args.get("path", "") or "")
    match name:
        case "edit" if args.get("diff"):
            return Diff(text=str(args["diff"]), path=path, max_lines=DIFF_LINES)
        case "edit" if "old" in args:
            new = str(args.get("new", ""))
            return Diff(
                old=str(args.get("old", "")),
                new=new,
                path=_name(path),
                start=_line_of(path, new, place),
                max_lines=DIFF_LINES,
            )
        case "multi_edit" if isinstance(args.get("edits"), list):
            edits = [e for e in args["edits"] if isinstance(e, dict) and "old" in e]
            if not edits:
                return None
            # one title for all changes; each change is its own short diff
            texts = [(str(e.get("old", "")), str(e.get("new", ""))) for e in edits]
            changed = [line for text in texts for line in compared(*text, 0)]
            diffs: list[Component] = [_title(path, *counts(changed))] if path else []
            diffs += [
                Diff(
                    old=old,
                    new=new,
                    start=_line_of(path, new, place),
                    max_lines=DIFF_LINES // 2,
                )
                for old, new in texts
            ]
            return Stack(children=diffs)
        case "write" if "content" in args:
            return Diff(
                old="",
                new=str(args.get("content", "")),
                path=_name(path),
                max_lines=DIFF_LINES // 2,
            )
        case _ if name in SENDS and args.get("message"):
            note = _sent(output).get("note")
            lines = [Text(str(args["message"]))]
            return Stack(
                children=lines + ([Text(str(note), tone="muted")] if note else [])
            )
    return None


def tool_summary(
    name: str,
    args: Any,
    output: str,
    place: "MediaPlace | None" = None,
    limit: int = 80,
) -> str:
    """What the folded cell of a finished call says in ``limit`` columns; its title names
    the receiver."""
    if name == "canvas" and _made_pearl(args, output):
        return say("to see it: {command}", command="/pearls")
    if name == "ask":
        return result_summary(told(output), limit)
    if name == "group_add_node" and (joined := _sent(output).get("name")):
        return one_line(say("{name} joined · @{name} or alt+↓", name=joined), limit)
    if name in SENDS and isinstance(args, dict) and args.get("message"):
        message, note = str(args["message"]), _sent(output).get("note")
        if note:
            said = one_line(str(note), limit // 2)
            return f"{one_line(message, limit - cell_len(said) - 3)} · {said}"
        return one_line(message, limit)
    return result_summary(output, limit)


def _made_pearl(args: Any, output: str) -> bool:
    """Whether a canvas call kept a new version of a pearl."""
    action = args.get("action") if isinstance(args, dict) else ""
    return action in ("make", "edit") and bool(_VERSION.match(output))


def _sent(output: str) -> dict[str, Any]:
    """The answer of a tool that sends, or nothing when it is no JSON object."""
    try:
        answer = json.loads(output)
    except ValueError:
        return {}
    return answer if isinstance(answer, dict) else {}


# files larger than this are not read to number a diff
NUMBER_MAX_BYTES = 2 * 1024 * 1024


def _title(path: str, comes: int, goes: int) -> Text:
    """The line a ``Diff`` with a path begins with."""
    return Text(
        spans=[
            {"text": _name(path) or signs_shown(path), "bold": True},
            {"text": f"  +{comes}", "tone": "ok"},
            {"text": f" -{goes}", "tone": "danger"},
        ]
    )


def _name(path: str) -> str | None:
    """The file name: the call's header already shows the whole path."""
    return signs_shown(Path(path).name) or None if path else None


def _line_of(path: str, text: str, place: MediaPlace | None) -> int:
    """The line of ``path`` where ``text`` now starts (1 when unknown)."""
    if not path or not text or (place is not None and place.is_away):
        return 1
    try:
        file = Path(path)
        if file.stat().st_size > NUMBER_MAX_BYTES:
            return 1
        content = file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return 1
    at = content.find(text)
    return content.count("\n", 0, at) + 1 if at >= 0 else 1


IMAGE_WIDTH = 48


def media_path(url: str, place: MediaPlace | None = None) -> Path | None:
    """The local file a media URL names (a path, ``file://`` or a session artifact)."""
    if url.startswith(("http://", "https://", "data:")):
        return None
    try:
        if artifact_reference(url) is not None:
            if place is None or not place.session_path:
                return None
            found = session_media_path(url, session_path=Path(place.session_path))
            return found if found is not None and found.is_file() else None
    except ValueError:
        return None
    if place is not None and place.is_away:
        return None
    path = file_reference_path(url) if url.startswith("file://") else Path(url)
    return path if path is not None and path.is_file() else None


def _in_a_session(url: str) -> bool:
    """Whether ``url`` names a file that a session keeps."""
    try:
        return artifact_reference(url) is not None
    except ValueError:
        return False


def _target(url: str, path: Path | None, place: MediaPlace | None) -> str:
    """What a click on the media's line opens; empty for a file that is out of reach."""
    if path is not None:
        return path.resolve().as_uri()
    if place is None or not place.server:
        is_path = not url.startswith(("http://", "https://")) and not _in_a_session(url)
        return "" if is_path and place is not None and place.is_away else url
    server = place.server.rstrip("/")
    if url.startswith("file://") and place.is_away:
        shown = {"conversation": place.conversation, "speaker": place.speaker}
        query = urlencode({"path": written_path(url), **shown})
        return f"{server}/api/files/raw?{query}"
    return server + url if url.startswith("/") else url


def link_of(url: str, place: MediaPlace | None) -> str:
    """What opening a file of the session opens."""
    return _target(url, media_path(url, place), place)


def image_cell(
    url: str,
    name: str = "",
    width: int = IMAGE_WIDTH,
    place: MediaPlace | None = None,
) -> Cell:
    """A transcript cell for a picture: drawn from a data URL or a local file (a session
    artifact included), with a link to open it; else only the link."""
    source: Any = None
    path = None
    label = say(name or "image")
    if url.startswith("data:") and "," in url:
        try:
            source = base64.b64decode(url.split(",", 1)[1], validate=False)
        except (binascii.Error, ValueError):
            source = None
    else:
        path = media_path(url, place)
        if path is not None:
            source, label = path, name or path.name
    label = signs_shown(label)
    children: list[Component] = []
    if source is not None:
        children.append(Image.from_file(source, width=width, alt=label))
    if not url.startswith("data:"):
        target = _target(url, path, place)
        children.append(
            Text(say("{label} · open", label=label), link=target or None, tone="muted")
        )
    return Cell(role="system", icon="🖼", title=label, children=children)


def media_cell(url: str, name: str, kind: str, place: MediaPlace | None = None) -> Cell:
    """Video or audio: no player in a terminal, so its file as a link to open elsewhere."""
    icon = "▶" if kind == "video" else "♪"
    path = media_path(url, place)
    target = _target(url, path, place)
    label = name or (path.name if path else url.rsplit("/", 1)[-1]) or kind
    label = signs_shown(label)
    # a file of a session has an address of the server, which tells nobody anything
    shown = label if path is None and url.startswith("/") else str(path or url)
    children: list[Component] = [
        Text(
            say("{shown} · open it in a player", shown=signs_shown(shown)),
            link=target or None,
            tone="muted",
        )
    ]
    return Cell(
        role="system", icon=icon, title=f"{say(kind)} · {label}", children=children
    )


def given_cell(
    url: str | Path, name: str, place: MediaPlace | None = None
) -> Cell | None:
    """A file that came with a message: a link that opens it as it was given; nothing for
    one that is not kept. A ``Path`` is a file of this computer."""
    if isinstance(url, Path):
        url, place = str(url), None
    path = media_path(url, place)
    if path is None and not _in_a_session(url):
        return None
    label = signs_shown(name or url.rsplit("/", 1)[-1])
    opens = say("{label} · open", label=label)
    shown = opens if path is None else signs_shown(str(path))
    link = Text(shown, link=_target(url, path, place) or None, tone="muted")
    return Cell(role="system", icon="⎘", title=label, children=[link])


def files_of(content: Any) -> list[tuple[str | Path, str]]:
    """(url, name) of the files in message content (parts or their dicts), a ``Path`` for
    one of this computer (:func:`of_this_computer`)."""
    found = []
    for part in content if isinstance(content, list) else ():
        if isinstance(part, dict) and part.get("type") == "file":
            file = part.get("file") or {}
            found.append((_written(file.get("path")), str(file.get("name") or "")))
        elif isinstance(part, FilePart):
            found.append((_written(part.path), part.name or ""))
    return [(url, name) for url, name in found if url]


def _written(path: Any) -> str | Path:
    return path if isinstance(path, Path) else str(path or "")


def of_this_computer(sent: Any, given: Any = None) -> Any:
    """A message that was written here, to be shown here: its files are those of this
    computer. ``given`` is what the creature got of it, part by part."""
    if not isinstance(sent, list):
        return sent if given is None else given
    shown = list(sent if given is None else given)
    for index, part in enumerate(sent):
        now = shown[index]
        now = now.to_dict() if hasattr(now, "to_dict") else now
        was = part.to_dict() if hasattr(part, "to_dict") else part
        if was.get("type") != "file" or now.get("type") != "file":
            continue
        if path := (was.get("file") or {}).get("path"):
            shown[index] = {**now, "file": {**now["file"], "path": Path(path)}}
    return shown


def media_of(content: Any) -> list[tuple[str, str, str]]:
    """(kind, url, name) of the pictures, videos and sounds in tool output parts."""
    if not isinstance(content, list):
        return []
    out = [("image", url, name) for url, name in images_of(content)]
    for part in content:
        file = part.get("file") if isinstance(part, dict) else None
        if not isinstance(file, dict) or part.get("type") != "file":
            continue
        mime = str(file.get("mime") or "")
        kind = mime.split("/", 1)[0]
        url = str(file.get("path") or "")
        if kind in ("video", "audio", "image") and url:
            out.append((kind, url, str(file.get("name") or "")))
    return out


def images_of(content: Any) -> list[tuple[str, str]]:
    """(url, name) of the image parts of message content (parts or their dicts)."""
    if not isinstance(content, list):
        return []
    out = []
    for part in content:
        if isinstance(part, dict):
            if part.get("type") != "image_url":
                continue
            image = part.get("image_url") or {}
            meta = part.get("meta") or {}
            url = image.get("url", "") if isinstance(image, dict) else str(image)
            name = meta.get("source_name") or part.get("source_name") or ""
        elif getattr(part, "type", "") == "image_url":
            url, name = getattr(part, "url", ""), getattr(part, "source_name", "") or ""
        else:
            continue
        if url:
            out.append((str(url), str(name)))
    return out
