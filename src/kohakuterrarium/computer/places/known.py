"""The places this version of KohakuTerrarium knows."""

from kohakuterrarium.computer.linux.docker.place import DockerPlace
from kohakuterrarium.computer.places.protocol import Place

_PLACES: dict[str, Place] = {place.id: place for place in (DockerPlace(),)}


def known_places() -> dict[str, Place]:
    """Every place by its id, whether it can be used on this computer or not."""
    return dict(_PLACES)
