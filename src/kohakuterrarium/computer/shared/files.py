"""Whether a file is there, and has something in it."""

from pathlib import Path

# A log grows at its end.
READ_BYTES = 1_000_000


def is_there(path: Path, text: str = "") -> bool:
    """Whether ``path`` exists and, with ``text``, its last part has that in it."""
    if not text:
        return path.exists()
    try:
        with path.open("rb") as file:
            file.seek(max(0, path.stat().st_size - READ_BYTES))
            read = file.read()
    except OSError:
        return False
    # PowerShell writes its files in UTF-16
    return any(text.encode(code) in read for code in ("utf-8", "utf-16-le"))
