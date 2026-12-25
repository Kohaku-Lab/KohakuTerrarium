"""The encoding and the line ending of a text file, so that a change of it keeps both."""

from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.utils.file.text.encoding import Encoding, load_text

LF = "\n"
CRLF = "\r\n"
CR = "\r"


@dataclass(frozen=True)
class TextForm:
    """How text whose lines end in ``\\n`` becomes the bytes of one file."""

    encoding: Encoding = Encoding()
    newline: str = LF

    def to_bytes(self, text: str) -> bytes:
        """The bytes of ``text``; raises ``ValueError`` for a character without any."""
        if self.newline != LF:
            text = plain_lines(text, self.newline).replace(LF, self.newline)
        try:
            return self.encoding.encode(text)
        except UnicodeEncodeError as error:
            raise ValueError(
                f"Nothing was written: the file is in {self.encoding.label}, which has "
                f"no {text_of(error)}. Use other characters, or replace the whole file "
                "with write, which makes it UTF-8 then."
            ) from error


def text_of(error: UnicodeEncodeError) -> str:
    """The characters that an encoding does not have."""
    return repr(error.object[error.start : error.end][:20])


def newline_of(text: str) -> str:
    """The line ending of ``text``: that of its first line."""
    index = text.find(LF)
    if index < 0:
        return CR if CR in text else LF
    return CRLF if text[index - 1 : index] == CR else LF


def plain_lines(text: str, newline: str = CRLF) -> str:
    """``text`` with ``\\n`` for each ``newline`` and each ``\\r\\n``."""
    text = text.replace(CRLF, LF)
    return text.replace(CR, LF) if newline == CR else text


def read_form(path: str | Path) -> tuple[str, TextForm]:
    """The text of the file at ``path``, its lines ending in ``\\n``, and its form."""
    raw, encoding = load_text(path)
    newline = newline_of(raw)
    return plain_lines(raw, newline), TextForm(encoding, newline)


__all__ = ["CR", "CRLF", "LF", "TextForm", "newline_of", "plain_lines", "read_form"]
