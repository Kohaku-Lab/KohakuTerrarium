"""The output of a command as text, whatever its programs write it in."""

import sys

from kohakuterrarium.utils.file.encoding import mostly_utf8, utf16_of

_HEAD = 8192
# What programs of Windows write in when nothing tells them otherwise.
_CONSOLE = "oem" if sys.platform == "win32" else ""


def output_text(raw: bytes) -> str:
    """``raw`` as text with ``\\n`` at the end of each line."""
    return decode_output(raw).replace("\r\n", "\n").replace("\r", "\n")


def decode_output(raw: bytes) -> str:
    """``raw`` as text with the line ends it has.

    A line that is not UTF-8 is read as Windows writes it on a console.
    """
    if utf16 := utf16_of(raw[:_HEAD]):
        return raw.removeprefix(utf16.bom).decode(utf16.name, "replace")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return "\n".join(map(_line, raw.split(b"\n")))


def _line(raw: bytes) -> str:
    if _CONSOLE and not mostly_utf8(raw):
        try:
            return raw.decode(_CONSOLE)
        except UnicodeDecodeError:
            pass
    return raw.decode("utf-8", "replace")


__all__ = ["decode_output", "output_text"]
