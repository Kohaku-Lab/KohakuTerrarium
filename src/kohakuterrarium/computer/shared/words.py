"""Words as a program beside a screen names them."""

from typing import Any

from kohakuterrarium.computer.places.protocol import Words


def words_of(rows: list[dict[str, Any]]) -> list[Words]:
    """The lines that were read; a desktop made by an older version names no parts."""
    return [
        Words(**{**row, "parts": tuple(Words(**part) for part in row.get("parts", ()))})
        for row in rows
    ]
