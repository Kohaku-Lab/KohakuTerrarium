"""The part of ``kt doctor`` about the way to the internet."""

import asyncio

from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.launcher.outside.proxies import SOMEWHERE, proxy_for
from kohakuterrarium.launcher.outside.told import shown, way_of
from kohakuterrarium.launcher.outside.trust import named_file
from kohakuterrarium.utils.outside.clients import async_client
from kohakuterrarium.utils.outside.refused import unreached

# What installs and updates of KT and its packages need.
PLACES = (SOMEWHERE, "https://pypi.org/simple/pip/")
_SECONDS = 8.0


def way_out() -> str:
    """The proxy and the certificates in use."""
    proxy = shown(proxy_for(SOMEWHERE))
    said = say("through the proxy {proxy}", proxy=proxy) if proxy else say("no proxy")
    if file := named_file():
        said += "  " + say("certificates only from {file}", file=file)
    return said


def out_of_reach() -> list[str]:
    """What stands in the way to :data:`PLACES`, each thing once, with what helps."""
    return asyncio.run(_look())


async def _look() -> list[str]:
    async with async_client(timeout=_SECONDS) as client:
        said = await asyncio.gather(*(_ask(client, place) for place in PLACES))
    return list(dict.fromkeys(filter(None, said)))


async def _ask(client: object, place: str) -> str:
    """Why ``place`` is not reached, or ``""``; any answer will do."""
    try:
        await asyncio.wait_for(client.head(place), _SECONDS)
    except Exception as error:  # Whatever it is, it is told.
        way = way_of(error)
        return reason(way.plain() if way else unreached(error, place).plain())
    return ""


__all__ = ["PLACES", "out_of_reach", "way_out"]
