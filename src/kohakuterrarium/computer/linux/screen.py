"""A Linux screen, reached through the program that runs beside it."""

import asyncio
import base64
from typing import Any

from kohakuterrarium.computer.places.protocol import Features, Region, Window, Words
from kohakuterrarium.computer.shared.connection import HandConnection
from kohakuterrarium.computer.shared.picture import VIEW_QUALITY
from kohakuterrarium.computer.shared.watch import LOOK_EVERY_S
from kohakuterrarium.computer.shared.words import words_of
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

    async def view(
        self,
        *,
        fresh: bool = False,
        fit: tuple[int, int] | None = None,
        quality: int = VIEW_QUALITY,
        wait: float = 0.0,
    ) -> bytes | None:
        answer = await self._hand.ask(
            "view",
            gives_way=wait > 0,
            fresh=fresh,
            fit=fit,
            quality=quality,
            wait=wait,
        )
        if answer["data"]:
            return base64.b64decode(answer["data"])
        if not answer.get("waited"):
            # a program of an older version looks once and does not wait
            await asyncio.sleep(min(wait, LOOK_EVERY_S))
        return None

    async def windows(self) -> list[Window]:
        return [Window(**row) for row in (await self._hand.ask("windows"))["windows"]]

    async def words(self, region: Region | None = None) -> list[Words]:
        return words_of((await self._hand.ask("words", region=region))["words"])

    async def exists(self, path: str) -> bool:
        return (await self._hand.ask("exists", path=path))["exists"]

    async def perform(self, step: dict[str, Any]) -> dict[str, Any] | None:
        return (await self._hand.ask("step", step=step))["note"]

    async def let_go(self) -> None:
        await self._hand.ask("let_go")

    async def close(self) -> None:
        await self._hand.close()
