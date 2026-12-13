"""Recover a file's line-ending style so a read-modify-write can restore it.

The text tools decode files with universal newlines, so a CRLF file arrives as
plain ``\\n`` text. Writing that text back untouched converts every line ending
in the file, which turns a one-line edit into a whole-file diff. These helpers
report the ending the file already used so the write can put it back.
"""

from pathlib import Path

CRLF = "\r\n"
LF = "\n"

_PROBE_BYTES = 64 * 1024


def detect_newline(path: Path | str) -> str:
    """Return the line ending *path* uses, for ``open(..., newline=...)``.

    The first line break in the file decides: a ``\\r\\n`` pair means the file
    is CRLF, a bare ``\\n`` means LF. Files are read in chunks, so a long first
    line does not fall back to the wrong ending.

    Args:
        path: File to inspect. It is only read, never modified.

    Returns:
        ``"\\r\\n"`` or ``"\\n"``. Unreadable files and files without a line
        break report ``"\\n"``, the ending an empty write would produce anyway.
    """
    try:
        with open(path, "rb") as handle:
            carried = b""
            while chunk := handle.read(_PROBE_BYTES):
                data = carried + chunk
                index = data.find(b"\n")
                if index >= 0:
                    is_crlf = index > 0 and data[index - 1 : index] == b"\r"
                    return CRLF if is_crlf else LF
                # Keep the last byte so a "\r" ending one chunk still pairs
                # with a "\n" starting the next.
                carried = data[-1:]
    except OSError:
        return LF
    return LF
