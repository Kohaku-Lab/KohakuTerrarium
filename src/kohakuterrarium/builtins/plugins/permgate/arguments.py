"""A tool call's arguments as the person who approves it reads them."""

import json
import unicodedata
from collections.abc import Callable
from textwrap import indent
from typing import Any

from kohakuterrarium.core.jobs.label import SUBJECT_ARGS
from kohakuterrarium.utils.wording.language import english

# The most of one value that a question carries, in UTF-8 bytes.
MAX_VALUE_BYTES = 64 * 1024
# Call bookkeeping the framework adds beside the tool's own arguments.
_FRAMEWORK_KEYS = frozenset({"_tool_call_id"})
# Control, format, surrogate, line- and paragraph-separator characters.
_HIDDEN_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Zl", "Zp"})


def shown_args(args: dict[str, Any], within: bool = False) -> list[dict[str, Any]]:
    """The call's arguments, each as ``{"name", "value"}`` text: its command or file, then the rest in order.

    Characters that a display would hide or act on are written as escapes. A
    value over ``MAX_VALUE_BYTES`` holds its start only and has ``truncated``
    set and ``size``, the bytes of the whole value. A list of objects shown
    whole has ``items`` too: the arguments of each of them (``within``: not so).
    """
    shown = []
    for key, value in sorted(args.items(), key=lambda arg: arg[0] not in SUBJECT_ARGS):
        if key in _FRAMEWORK_KEYS:
            continue
        text, size = _cut(_as_text(value))
        entry = {"name": _visible(str(key)), "value": _visible(text)}
        if size is not None:
            entry |= {"truncated": True, "size": size}
        elif not within and _is_list_of_objects(value):
            entry["items"] = [shown_args(item, within=True) for item in value]
        shown.append(entry)
    return shown


def describe_args(
    shown: list[dict[str, Any]], say: Callable[..., str] = english
) -> str:
    """The arguments from :func:`shown_args`, one ``name: value`` entry per line.

    Values of several lines are indented under their name; one that was cut
    ends with a line that says so, in the language of ``say``.
    """
    entries = []
    for arg in shown:
        text = arg["value"]
        if "size" in arg:
            part, size = _kb(MAX_VALUE_BYTES), _kb(arg["size"])
            text += "\n" + say("[cut: {part} of {size} KB shown]", part=part, size=size)
        entries.append(_entry(arg["name"], text))
    return "\n".join(entries)


def _is_list_of_objects(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(v, dict) for v in value)


def _entry(name: str, text: str) -> str:
    name = name.replace("\n", "\\n")
    if "\n" in text:
        return f"{name}:\n{indent(text, '  ', lambda line: True)}"
    return f"{name}: {text}"


def _takes_lines(value: Any) -> bool:
    return isinstance(value, (dict, list)) or "\n" in str(value)


def _laid_out(value: Any) -> str:
    """A value within another: each part on lines of its own, set in under its name."""
    if isinstance(value, dict) and value:
        return "\n".join(_entry(str(k), _laid_out(v)) for k, v in value.items())
    if isinstance(value, list) and any(map(_takes_lines, value)):
        parts = (indent(_laid_out(v), "  ", lambda line: True) for v in value)
        return "\n".join(f"- {part[2:]}" for part in parts)
    if isinstance(value, str) and value:
        return value
    return json.dumps(value, ensure_ascii=False, default=str)


def _kb(size: int) -> int:
    return -(-size // 1024)


def _cut(text: str) -> tuple[str, int | None]:
    """``text`` within the limit, and the size of the whole when it was over."""
    data = text.encode("utf-8", "surrogatepass")
    if len(data) <= MAX_VALUE_BYTES:
        return text, None
    end = MAX_VALUE_BYTES
    while data[end] & 0xC0 == 0x80:
        end -= 1
    return data[:end].decode("utf-8", "surrogatepass"), len(data)


def _as_text(value: Any) -> str:
    if isinstance(value, (dict, list)):
        return _laid_out(value)
    return str(value)


def _visible(text: str) -> str:
    """``text`` with control and invisible format characters escaped."""
    return "".join(
        (
            char
            if char in "\n\t" or unicodedata.category(char) not in _HIDDEN_CATEGORIES
            else char.encode("unicode_escape").decode("ascii")
        )
        for char in text.replace("\r\n", "\n")
    )
