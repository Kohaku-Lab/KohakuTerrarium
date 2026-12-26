"""Which files the ``read`` of KT shows as something else than text."""

from pathlib import Path

from kohakuterrarium.core.given.played.recording import may_be_played

PICTURES = frozenset({".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg"})


def is_media(path: Path) -> bool:
    """A picture, a PDF, a sound or a video: KT opens a copy of it itself."""
    if not path.is_file():
        return False
    suffix = path.suffix.lower()
    return suffix in PICTURES or suffix == ".pdf" or may_be_played(path)


__all__ = ["is_media"]
