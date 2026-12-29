"""A link as a QR code that a page can draw, and the code of a desk as the pages show it."""

from collections.abc import Iterable
from functools import lru_cache
from typing import TYPE_CHECKING, Any

from kohakuterrarium.api.remote_access.pairing.desk import PairingDesk, shown
from kohakuterrarium.utils.deferred import deferred_module

if TYPE_CHECKING:
    from kohakuterrarium.api.remote_access.opening import Opening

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


picture = lru_cache(maxsize=32)(qr_path)


def shown_code(
    desk: PairingDesk, openings: "Iterable[Opening]"
) -> dict[str, Any] | None:
    """The code to use now; ``link`` and ``qr`` lead to the first of the ``openings``,
    and ``links`` has one for each."""
    code = desk.code
    links = [
        {
            "way": opening.way.id,
            "address": opening.origin,
            "link": f"{opening.origin}/#pair={code}",
            "qr": picture(f"{opening.origin}/#pair={code}"),
        }
        for opening in (openings if code else ())
    ]
    if not links:
        return None
    return {
        "text": shown(code),
        "link": links[0]["link"],
        "qr": links[0]["qr"],
        "links": links,
        "seconds_left": desk.seconds_left(),
    }


__all__ = ["picture", "qr_path", "shown_code"]
