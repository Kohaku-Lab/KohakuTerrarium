"""The output of a command as text, whatever its programs write it in."""

import sys

from kohakuterrarium.utils.file.text.encoding import mostly_utf8, utf16_of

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
    return _lines(raw)


class OutputDecoder:
    """Reads output while it is written, each line as :func:`decode_output` does."""

    def __init__(self) -> None:
        self._rest = b""

    def decode(self, raw: bytes, ended: bool = False) -> str:
        """The text of what is new. The begin of a line that cannot be read yet waits for
        its end, or until the output has ``ended``."""
        raw = self._rest + raw
        cut = raw.rfind(b"\n") + 1
        whole, begun = raw[:cut], raw[cut:]
        read = len(begun)
        if not ended and read < _HEAD:
            try:
                begun.decode("utf-8")
            except UnicodeDecodeError as error:
                read = error.start
        self._rest = begun[read:]
        return _lines(whole) + _lines(begun[:read])


def _lines(raw: bytes) -> str:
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


__all__ = ["OutputDecoder", "decode_output", "output_text"]
