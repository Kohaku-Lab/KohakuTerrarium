"""What the user points at on the canvas, as the model reads it.

A client sends it as a file part of the message, with ``POINTING_MIME`` and a JSON
object as its content: ``pearl_id``, ``title``, ``kind``, ``version`` and ``place``.
The place comes from the pearl itself, so it reaches the model as untrusted text.
"""

import json
from typing import Any

POINTING_MIME = "application/vnd.kt.pointing+json"
# The most characters of each field of a place.
_PLACE_FIELDS = {"element": 300, "text": 800}
_MAX_NAME = 200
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


def _line_range(lines: Any) -> str:
    if not isinstance(lines, list) or len(lines) != 2 or not all(map(_is_count, lines)):
        return ""
    first, last = sorted(lines)
    return str(first) if first == last else f"{first}-{last}"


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


__all__ = ["POINTING_MIME", "is_pointing", "pointing_text"]
