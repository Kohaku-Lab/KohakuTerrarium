"""A Linux screen, reached through the program that runs beside it."""

import base64
from typing import Any

from kohakuterrarium.computer.shared.connection import HandConnection
from kohakuterrarium.computer.places.protocol import Features, Region, Window, Words
from kohakuterrarium.computer.steps.kinds import KINDS

OWN_LINUX = Features(
    steps=frozenset(KINDS),
    about="a Linux desktop of your own; `sudo apt-get install` works there, and "
    "`/work` is the project folder, if the user lets you have it",
)
USERS_LINUX = Features(
    steps=frozenset(KINDS),
    about="a screen of your own on the user's Linux computer, with its programs and "
    "files; the project folder has the path it always has",
    walled=False,
    installs=False,
)


class LinuxScreen:
    """The ``Screen`` of a Linux desktop, wherever that desktop runs."""

    note = ""
    away = False

    def __init__(self, connection: HandConnection, size: tuple[int, int]) -> None:
        self._hand = connection
        self._size = size

    @classmethod
    async def connect(cls, command: list[str]) -> "LinuxScreen":
        """Start the program beside the screen with ``command``."""
        connection = await HandConnection.start(command)
        size = await connection.ask("size")
        return cls(connection, (size["width"], size["height"]))

    @property
    def size(self) -> tuple[int, int]:
        return self._size

    @property
    def alive(self) -> bool:
        return self._hand.alive

    async def picture(
        self, region: Region | None = None, *, pointer: bool = True
    ) -> bytes:
        answer = await self._hand.ask("picture", region=region, pointer=pointer)
        return base64.b64decode(answer["data"])

    async def view(self, *, fresh: bool = False) -> bytes | None:
        data = (await self._hand.ask("view", fresh=fresh))["data"]
        return base64.b64decode(data) if data else None

    async def windows(self) -> list[Window]:
        return [Window(**row) for row in (await self._hand.ask("windows"))["windows"]]

    async def words(self, region: Region | None = None) -> list[Words]:
        rows = (await self._hand.ask("words", region=region))["words"]
        return [_words(row) for row in rows]

    async def exists(self, path: str) -> bool:
        return (await self._hand.ask("exists", path=path))["exists"]

    async def perform(self, step: dict[str, Any]) -> dict[str, Any] | None:
        return (await self._hand.ask("step", step=step))["note"]

    async def let_go(self) -> None:
        await self._hand.ask("let_go")

    async def close(self) -> None:
        await self._hand.close()


def _words(row: dict[str, Any]) -> Words:
    """A line that was read; a desktop made by an older version names no parts."""
    parts = tuple(Words(**part) for part in row.get("parts", ()))
    return Words(**{**row, "parts": parts})
