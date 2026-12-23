"""A link as a QR code that a page can draw."""

from typing import Any

from kohakuterrarium.utils.deferred import deferred_module

segno = deferred_module("segno")


def qr_path(link: str) -> dict[str, Any]:
    """The code as one SVG path on a square of ``size`` modules, quiet zone included."""
    rows = [list(row) for row in segno.make(link, error="m").matrix_iter(border=2)]
    parts = [
        f"M{x} {y}h1v1h-1z"
        for y, row in enumerate(rows)
        for x, dark in enumerate(row)
        if dark
    ]
    return {"size": len(rows), "path": "".join(parts)}


__all__ = ["qr_path"]
