"""What the terminal says of a tunnel program that KT downloads."""

from kohakuterrarium.cli.words import say
from kohakuterrarium.cli.words.layout import wrapped

_LINE = 78


def tell_download(name: str, source: str, size: int) -> None:
    """Name the program that is fetched now, its source, its size and whose terms apply."""
    needed = say(
        "This way needs {name}, a program by Cloudflare. KT downloads it from "
        "{source} ({size} MB) and checks its fingerprint. Cloudflare's terms apply: "
        "cloudflare.com/website-terms",
        name=name,
        source=source,
        size=_megabytes(size),
    )
    print("\n".join(wrapped(needed, _LINE)))


def show_progress(done: int, size: int) -> None:
    """Rewrite the line that says how much has arrived."""
    far = say("{done} of {size} MB", done=_megabytes(done), size=_megabytes(size))
    print(f"\r  {far}", end="", flush=True)


def _megabytes(size: int) -> str:
    return f"{size / 1e6:.0f}"


__all__ = ["show_progress", "tell_download"]
