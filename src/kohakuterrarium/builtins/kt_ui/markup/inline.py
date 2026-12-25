"""The words of a ``<ui>`` block: HTML that stands inside a sentence as Markdown, entities as
characters, and text that must reach the spec without being read as a template."""

import re
import textwrap
from typing import Any

from kohakuterrarium.builtins.kt_ui.markup.words import INLINE

ENTITIES = {
    "amp": "&",
    "lt": "<",
    "gt": ">",
    "quot": '"',
    "apos": "'",
    "nbsp": "\u00a0",
    "hellip": "…",
    "mdash": "—",
    "ndash": "–",
    "times": "×",
    "divide": "÷",
    "deg": "°",
    "copy": "©",
    "rarr": "→",
    "larr": "←",
    "middot": "·",
    "bull": "•",
    "lsquo": "‘",
    "rsquo": "’",
    "ldquo": "“",
    "rdquo": "”",
    "check": "✓",
    "le": "≤",
    "ge": "≥",
    "ne": "≠",
}
_ENTITY = re.compile(r"&(?:#(\d{1,6})|#[xX]([0-9a-fA-F]{1,5})|([a-z]+));")
_CODE = re.compile(r"(```.*?(?:```|$)|`[^`\n]*`)", re.DOTALL)
_BREAK = re.compile(r"[ \t]*<br\s*/?>[ \t]*\n?", re.IGNORECASE)
_LINK = re.compile(
    r"<a\s[^<>]*?href=[\"'{]*([^\"'}\s>]+)[^<>]*>(.*?)</a\s*>",
    re.IGNORECASE | re.DOTALL,
)
_IMAGE = re.compile(r"<img\s[^>]*?src=[\"']([^\"']+)[\"'][^>]*>", re.IGNORECASE)
_ALT = re.compile(r"alt=[\"']([^\"']*)[\"']", re.IGNORECASE)
_CODE_TAG = re.compile(r"<code(?:\s[^<>]*)?>([^`\n]*?)</code\s*>", re.IGNORECASE)
# one that is not closed ends with its paragraph
_PAIRS = [
    (
        re.compile(
            rf"<{name}(?:\s[^<>]*)?>(\s*)(.*?)(\s*)(?:</{name}\s*>|(?=\n[ \t]*\n)|\Z)",
            re.IGNORECASE | re.DOTALL,
        ),
        mark,
    )
    for name, mark in INLINE.items()
    if name != "br"
]
_LONE_CLOSE = re.compile(
    rf"</(?:{'|'.join(name for name in INLINE if name != 'br')})\s*>", re.IGNORECASE
)


def decode(text: str) -> str:
    """``text`` with the entities of HTML as the characters they stand for."""
    if "&" not in text:
        return text

    def one(found: re.Match) -> str:
        digits, hexed, name = found.groups()
        if name:
            return ENTITIES.get(name, found.group(0))
        code = int(digits) if digits else int(hexed, 16)
        known = 31 < code < 0x110000 and not 0xD7FF < code < 0xE000
        return chr(code) if known else found.group(0)

    return _ENTITY.sub(one, text)


def clean(text: str) -> str:
    """Drop blank edge lines, dedent and trim."""
    lines = text.split("\n")
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return textwrap.dedent("\n".join(lines)).strip()


def _as_markdown(text: str) -> str:
    if "<" in text:
        text = _CODE_TAG.sub(lambda m: f"`{m.group(1)}`", text)
        text = _LINK.sub(lambda m: f"[{m.group(2)}]({m.group(1)})", text)
        text = _IMAGE.sub(_picture, text)
        for pattern, mark in _PAIRS:
            text = pattern.sub(
                lambda m, mark=mark: f"{m[1]}{mark}{m[2]}{mark}{m[3]}" if m[2] else "",
                text,
            )
        text = _LONE_CLOSE.sub("", text)
        lines = text.split("\n")
        text = "\n".join(
            _BREAK.sub(" " if line.lstrip().startswith("|") else "\n", line)
            for line in lines
        )
    return decode(text)


def _picture(found: re.Match) -> str:
    alt = _ALT.search(found.group(0))
    return f"![{alt.group(1) if alt else ''}]({found.group(1)})"


def markdown(text: str) -> str:
    """Loose words of a block as Markdown; what is written as code stays as it is."""
    if "<" not in text and "&" not in text:
        return text
    parts = _CODE.split(text)
    return "".join(
        part if i % 2 else _as_markdown(part) for i, part in enumerate(parts)
    )


def text_node(value: str) -> dict[str, Any]:
    return {"type": "text", "value": value}


def guard(text: str) -> str:
    """``text`` for a spec, where ``{{`` would begin a template."""
    return text.replace("{{", '{{ "{{" }}') if "{{" in text else text


__all__ = ["ENTITIES", "clean", "decode", "guard", "markdown", "text_node"]
