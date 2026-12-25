"""A Linux screen, reached through the program that runs beside it."""

from kohakuterrarium.computer.places.protocol import Features
from kohakuterrarium.computer.shared.connection import HandConnection
from kohakuterrarium.computer.shared.desktop import DesktopScreen
from kohakuterrarium.computer.steps.kinds import OF_A_DESKTOP

STEPS = OF_A_DESKTOP | {"open"}
OWN_LINUX = Features(
    steps=STEPS,
    about="a Linux desktop of your own; `sudo apt-get install` works there, and "
    "`/work` is the project folder, if the user lets you have it; nobody hears its "
    "sound, but programs play, and `ffmpeg -f pulse -i default` records them",
)
USERS_LINUX = Features(
    steps=STEPS,
    about="a screen of your own on the user's Linux computer, with its programs and "
    "files; the project folder has the path it always has",
    walled=False,
)


class LinuxScreen(DesktopScreen):
    """The ``Screen`` of a Linux desktop, wherever that desktop runs."""

    @classmethod
    async def connect(cls, command: list[str]) -> "LinuxScreen":
        """Start the program beside the screen with ``command``."""
        connection = await HandConnection.start(command)
        size = await connection.ask("size")
        return cls(connection, (size["width"], size["height"]))
