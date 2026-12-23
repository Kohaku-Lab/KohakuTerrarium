"""A Linux screen, reached through the program that runs beside it."""

import base64
from typing import Any

from kohakuterrarium.computer.linux.connection import HandConnection
from kohakuterrarium.computer.places.protocol import Features, Region, Window, Words
from kohakuterrarium.computer.steps.kinds import KINDS

LINUX_FEATURES = Features(steps=frozenset(KINDS))


class LinuxScreen:
    """The ``Screen`` of a Linux desktop, wherever that desktop runs."""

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
        return [Words(**row) for row in rows]

    async def exists(self, path: str) -> bool:
        return (await self._hand.ask("exists", path=path))["exists"]

    async def perform(self, step: dict[str, Any]) -> dict[str, Any] | None:
        return (await self._hand.ask("step", step=step))["note"]

    async def let_go(self) -> None:
        await self._hand.ask("let_go")

    async def close(self) -> None:
        await self._hand.close()
