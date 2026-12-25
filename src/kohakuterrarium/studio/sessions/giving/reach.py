"""What the giver of a copy may read of the files it shows."""

from dataclasses import dataclass

from kohakuterrarium.terrarium.service.open_folders import CallerPlaces


@dataclass(frozen=True)
class Reach:
    """The own files of KohakuTerrarium are ``private_closed``, except for the places ``here``."""

    private_closed: bool = True
    here: CallerPlaces | None = None


__all__ = ["Reach"]
