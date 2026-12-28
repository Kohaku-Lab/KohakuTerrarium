"""Whether the picture library of this computer has WebP; that of Android has none."""

from kohakuterrarium.utils.deferred import deferred_module

Image = deferred_module("PIL.Image")


def has_webp() -> bool:
    """Whether Pillow reads and writes WebP here."""
    Image.init()
    return "WEBP" in Image.SAVE


__all__ = ["has_webp"]
