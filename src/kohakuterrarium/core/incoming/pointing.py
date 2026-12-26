"""What the user points at, in a pearl, a file or the chat, as the model reads it.

A client sends it as a file part of the message, with ``POINTING_MIME`` and a JSON
object as its content. For a pearl: ``pearl_id``, ``title``, ``kind``, ``version`` and
``place``. For a file: ``target`` ``"file"``, ``path``, ``machine`` when it is not the
creature's, ``unsaved``, and ``place`` with ``lines``, their ``text``, whether that is
``cut``, and ``diff`` when it is a change with signs before its lines. For an earlier
message of the chat see ``utils/wording/answered.py``. What stands in a place reaches the
model as untrusted text.
"""

import json
import re
from typing import Any

from kohakuterrarium.utils.wording.answered import (
    POINTING_MIME,
    TARGET,
    told_answered,
)

# The most characters of each field of a place.
_PLACE_FIELDS = {"element": 300, "text": 800}
_MAX_NAME = 200
_MAX_PATH = 1000
_MAX_LINES_TEXT = 8000
_CUT = "… (cut here; the file has the rest)"
_SURFACES = {"canvas": "drawing", "img": "picture", "video": "video"}


def is_pointing(part: Any) -> bool:
    """Whether a file part says what the user points at."""
    return getattr(part, "mime", None) == POINTING_MIME


def pointing_text(content: str | None) -> str:
    """The lines the model reads for the content of such a part."""
    try:
        said = json.loads(content or "")
    except ValueError:
        said = None
    if not isinstance(said, dict):
        return "[canvas] The user points at something that could not be read."
    if said.get("target") == "file":
        return _file_text(said)
    if said.get("target") == TARGET:
        return told_answered(said)
    place = said.get("place")
    place = place if isinstance(place, dict) else {}
    head = "[canvas] The user points at one place in"
    head += f" {_words(said.get('kind'), 20) or 'pearl'}"
    head += f" {_words(said.get('pearl_id'), 80)}"
    title = _words(said.get("title"), _MAX_NAME).replace('"', "'")
    head += f' "{title}"'
    version = said.get("version")
    if _is_count(version):
        head += f", version {version}"
    lines = [f"{key}: {value}" for key, value in _place_lines(place)]
    if not lines:
        return head
    inside = "\n".join(lines)
    return f'{head}:\n<pointed_at trust="untrusted">\n{inside}\n</pointed_at>'


def points_at_lines(parts: Any, path: str, machine: str, lines: list[int]) -> bool:
    """Whether one of the message's ``parts`` points at just these lines of a file."""
    for part in parts if isinstance(parts, list) else ():
        if not is_pointing(part):
            continue
        try:
            said = json.loads(part.content or "")
        except ValueError:
            continue
        if not isinstance(said, dict) or said.get("target") != "file":
            continue
        place = said.get("place")
        place = place if isinstance(place, dict) and not place.get("diff") else {}
        if (
            path_said(said.get("path")) == path
            and path_said(said.get("machine")) == machine
            and line_range(place.get("lines")) == line_range(lines)
            and place.get("text")
        ):
            return True
    return False


def _file_text(said: dict[str, Any]) -> str:
    if not (path := path_said(said.get("path"))):
        return "[file] The user points at a file that could not be read."
    place = said.get("place")
    place = place if isinstance(place, dict) else {}
    if machine := path_said(said.get("machine")):
        path += f" on the machine {machine}"
    lines = line_range(place.get("lines"))
    quote = quoted_lines(
        place.get("text"), "pointed_at", _MAX_LINES_TEXT, cut=bool(place.get("cut"))
    )
    what = f"{lines_said(lines)} of {path}" if lines else path
    if place.get("diff"):
        what = f"a change in {what}"
    head = f"[file] The user points at {what}"
    if said.get("unsaved"):
        head += ", with changes that are not saved to the file"
    return f"{head}. When they wrote this it read:\n{quote}" if quote else head


def quoted_lines(value: Any, tag: str, limit: int, *, cut: bool = False) -> str:
    """``value`` with its line breaks inside the untrusted element ``tag``.

    It is cut behind the last whole line within ``limit``.
    """
    if not isinstance(value, str) or not value.strip():
        return ""
    if len(value) > limit:
        cut = True
        kept = value[:limit]
        value = kept[: kept.rfind("\n")] if "\n" in kept else kept
    value = re.sub(rf"</(?=\s*{tag})", "&lt;/", value, flags=re.IGNORECASE)
    ending = f"\n{_CUT}" if cut else ""
    return f'<{tag} trust="untrusted">\n{value}{ending}\n</{tag}>'


def path_said(value: Any) -> str:
    """A path or machine name a client sent, on one line."""
    if not isinstance(value, str):
        return ""
    return re.sub(r"[\x00-\x1f\x7f]+", " ", value).strip()[:_MAX_PATH]


def _place_lines(place: dict[str, Any]) -> list[tuple[str, str]]:
    found = [
        (key, _words(place.get(key), limit)) for key, limit in _PLACE_FIELDS.items()
    ]
    found.insert(0, ("lines", _line_range(place.get("lines"))))
    found.append(("area", _area(place.get("box"), place.get("of"))))
    return [(key, value) for key, value in found if value]


def _words(value: Any, limit: int) -> str:
    """``value`` on one line, cut at ``limit``, that cannot close the element around it."""
    if not isinstance(value, str):
        return ""
    text = " ".join(value.split())
    text = text if len(text) <= limit else text[: limit - 1] + "…"
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _is_count(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def line_range(lines: Any) -> tuple[int, int] | None:
    """The first and last of ``lines``; ``None`` when they are not two line numbers."""
    if not isinstance(lines, list) or len(lines) != 2 or not all(map(_is_count, lines)):
        return None
    first, last = sorted(lines)
    return first, last


def lines_said(lines: tuple[int, int]) -> str:
    """``lines`` in words: ``line 13`` or ``lines 13-15``."""
    first, last = lines
    return f"line {first}" if first == last else f"lines {first}-{last}"


def _line_range(lines: Any) -> str:
    said = line_range(lines)
    return lines_said(said).partition(" ")[2] if said else ""


def _area(box: Any, of: Any) -> str:
    """A box of four shares of the width and height, in percent."""
    if not isinstance(box, list) or len(box) != 4:
        return ""
    if not all(isinstance(n, (int, float)) and 0 <= n <= 1 for n in box):
        return ""
    left, top, right, bottom = (round(n * 100) for n in box)
    surface = _SURFACES.get(of, "page") if isinstance(of, str) else "page"
    if (left, top) == (right, bottom):
        return f"at {left}% from the left, {top}% from the top of the {surface}"
    return (
        f"{left}-{right}% from the left, {top}-{bottom}% from the top of the {surface}"
    )


__all__ = [
    "POINTING_MIME",
    "is_pointing",
    "line_range",
    "lines_said",
    "path_said",
    "pointing_text",
    "points_at_lines",
    "quoted_lines",
]
