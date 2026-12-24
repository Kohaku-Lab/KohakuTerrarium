"""The question before KT downloads a tunnel program, and how far the download is."""

import sys

from kohakuterrarium.cli.words import say
from kohakuterrarium.cli.words.layout import wrapped

_LINE = 78


def agreed_to_download(name: str, source: str, size: int, unasked: str = "") -> bool:
    """Name the program, its source and size, and ask.

    Where nobody can answer it is a no, and ``unasked`` says what else to do.
    """
    needed = say(
        "This way needs {name}, a program by Cloudflare. KT would download it from "
        "{source} ({size} MB) and check its fingerprint. Cloudflare's terms apply: "
        "cloudflare.com/website-terms",
        name=name,
        source=source,
        size=_megabytes(size),
    )
    print("\n".join(wrapped(needed, _LINE)))
    try:
        # The null device of Windows calls itself a terminal and has no answer.
        answer = input(say("Download it? [y/N] ")) if sys.stdin.isatty() else None
    except EOFError:
        print()
        answer = None
    if answer is None:
        print(unasked or say("Not downloaded: run this in a terminal to answer."))
        return False
    if answer.strip().lower() not in ("y", "yes"):
        print(say("Not downloaded."))
        return False
    return True


def show_progress(done: int, size: int) -> None:
    """Rewrite the line that says how much has arrived."""
    far = say("{done} of {size} MB", done=_megabytes(done), size=_megabytes(size))
    print(f"\r  {far}", end="", flush=True)


def _megabytes(size: int) -> str:
    return f"{size / 1e6:.0f}"


__all__ = ["agreed_to_download", "show_progress"]
