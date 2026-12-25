"""The places this version of KohakuTerrarium knows."""

from kohakuterrarium.computer.android.place import AndroidPlace
from kohakuterrarium.computer.linux.direct.place import DirectPlace
from kohakuterrarium.computer.linux.docker.place import DockerPlace
from kohakuterrarium.computer.linux.wsl.place import WslPlace
from kohakuterrarium.computer.macos.place import MacPlace
from kohakuterrarium.computer.places.protocol import Place
from kohakuterrarium.computer.windows.place import WindowsPlace
from kohakuterrarium.computer.windows.seat.place import SeatPlace

_PLACES: dict[str, Place] = {
    place.id: place
    for place in (
        # as the page lists them, the usual one first
        *(WindowsPlace(), MacPlace(), DockerPlace(), WslPlace(), DirectPlace()),
        *(AndroidPlace(), SeatPlace()),
    )
}


def known_places() -> dict[str, Place]:
    """Every place by its id, whether it can be used on this computer or not."""
    return dict(_PLACES)
