"""Print a QR code in the terminal."""

import io
import sys

import segno


def print_qr(text: str) -> None:
    """Print ``text`` as a QR code, in plain characters where blocks are not available."""
    qr = segno.make(text, error="m")
    # Buffer Unicode output so legacy Windows encodings can fall back to ASCII.
    buf = io.StringIO()
    qr.terminal(out=buf, compact=True, border=1)
    try:
        sys.stdout.write(buf.getvalue())
        sys.stdout.flush()
    except UnicodeEncodeError:
        ascii_buf = io.StringIO()
        qr.terminal(out=ascii_buf, compact=False, border=1)
        ascii_text = ascii_buf.getvalue().replace("█", "##").replace(" ", "  ")
        sys.stdout.write(ascii_text)
        sys.stdout.flush()


__all__ = ["print_qr"]
