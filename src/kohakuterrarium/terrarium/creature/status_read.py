"""Read together, off the event loop, what the status of creatures needs from files."""

from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from typing import Any

from kohakuterrarium.terrarium.creature.model_names import model_names_read
from kohakuterrarium.terrarium.creature.screens import screens_read


@asynccontextmanager
async def status_read(creatures: Iterable[Any]) -> AsyncIterator[None]:
    """Inside the block the status of ``creatures`` reads no settings."""
    creatures = list(creatures)
    async with model_names_read(creatures), screens_read(creatures):
        yield


__all__ = ["status_read"]
