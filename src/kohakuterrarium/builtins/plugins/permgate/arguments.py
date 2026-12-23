"""A tool call's arguments as the person who approves it reads them."""

import json
import unicodedata
from textwrap import indent
from typing import Any

# The most of one value that a question carries, in UTF-8 bytes.
MAX_VALUE_BYTES = 64 * 1024
# Call bookkeeping the framework adds beside the tool's own arguments.
_FRAMEWORK_KEYS = frozenset({"_tool_call_id"})
# Control, format, surrogate, line- and paragraph-separator characters.
_HIDDEN_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Zl", "Zp"})


def shown_args(args: dict[str, Any]) -> list[dict[str, Any]]:
    """The call's arguments in order, each as ``{"name", "value"}`` text.

    Characters that a display would hide or act on are written as escapes. A
    value over ``MAX_VALUE_BYTES`` holds its start only and has ``truncated``
    set and ``size``, the bytes of the whole value.
    """
    shown = []
    for key, value in args.items():
        if key in _FRAMEWORK_KEYS:
            continue
        text, size = _cut(_as_text(value))
        entry = {"name": _visible(str(key)), "value": _visible(text)}
        if size is not None:
            entry |= {"truncated": True, "size": size}
        shown.append(entry)
    return shown


def describe_args(shown: list[dict[str, Any]]) -> str:
    """The arguments from :func:`shown_args`, one ``name: value`` entry per line.

    Values of several lines are indented under their name; one that was cut
    ends with a line that says so.
    """
    entries = []
    for arg in shown:
        name, text = arg["name"].replace("\n", "\\n"), arg["value"]
        if "size" in arg:
            text += f"\n[cut: {_kb(MAX_VALUE_BYTES)} of {_kb(arg['size'])} KB shown]"
        if "\n" in text:
            entries.append(f"{name}:\n{indent(text, '  ', lambda line: True)}")
        else:
            entries.append(f"{name}: {text}")
    return "\n".join(entries)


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
        return json.dumps(value, ensure_ascii=False, indent=2, default=str)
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
