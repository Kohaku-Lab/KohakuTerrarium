"""Text of what a command wrote, whose encoding nobody names."""

import sys

#: What a Windows program writes to a file or pipe when it is not UTF-8: the code page
#: of the console for console tools, that of the system for most others.
CONSOLE = "oem"
SYSTEM = "mbcs"


def decode_output(data: bytes, windows: str = CONSOLE) -> str:
    """``data`` as text: UTF-8, and on Windows ``windows`` for the lines that are not."""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        lines = data.splitlines(keepends=True)
        return "".join(_line(line, windows) for line in lines)


def _line(line: bytes, windows: str) -> str:
    for encoding in ("utf-8", *([windows] if sys.platform == "win32" else ())):
        try:
            return line.decode(encoding)
        except UnicodeDecodeError:
            continue
    return line.decode("utf-8", errors="replace")


__all__ = ["CONSOLE", "SYSTEM", "decode_output"]
