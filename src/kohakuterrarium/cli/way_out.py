"""The part of ``kt doctor`` about the way to the internet."""

import asyncio
from collections.abc import Iterable

from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.launcher import settings
from kohakuterrarium.launcher.feeds import manifest_url
from kohakuterrarium.launcher.outside.proxies import SOMEWHERE, proxy_for
from kohakuterrarium.launcher.outside.told import shown, way_of
from kohakuterrarium.launcher.outside.trust import named_file
from kohakuterrarium.packages.manifest import INDEX, own_index
from kohakuterrarium.packages.marketplace.marketplace import list_sources
from kohakuterrarium.utils.outside.clients import async_client
from kohakuterrarium.utils.outside.refused import unreached

_SECONDS = 8.0


def way_out() -> str:
    """The proxy and the certificates in use."""
    proxy = shown(proxy_for(SOMEWHERE))
    said = say("through the proxy {proxy}", proxy=proxy) if proxy else say("no proxy")
    if file := named_file():
        said += "  " + say("certificates only from {file}", file=file)
    return said


def places() -> list[str]:
    """Where installs and updates of KT and its packages come from; blocks.

    A mirror that the settings name stands for the place it replaces.
    """
    chosen, sources = settings.load(), list_sources()
    mirrored = chosen.feed.kind == "custom" and chosen.feed.url
    feed = manifest_url(chosen) if mirrored else SOMEWHERE
    libraries = [one.url for one in sources if one.url.startswith("http")]
    own = [url for url in libraries if "://raw.githubusercontent.com/" not in url]
    return list(dict.fromkeys([feed, own_index() or INDEX, *own]))


def out_of_reach(asked: Iterable[str]) -> list[str]:
    """What stands in the way to the addresses, each thing once, with what helps."""
    return asyncio.run(_look(asked))


async def _look(asked: Iterable[str]) -> list[str]:
    async with async_client(timeout=_SECONDS) as client:
        said = await asyncio.gather(*(_ask(client, place) for place in asked))
    return list(dict.fromkeys(filter(None, said)))


async def _ask(client: object, place: str) -> str:
    """Why ``place`` is not reached, or ``""``; any answer of its own will do."""
    try:
        await asyncio.wait_for(_answered(client, place), _SECONDS)
    except Exception as error:  # Whatever it is, it is told.
        way = way_of(error)
        return reason(way.plain() if way else unreached(error, place).plain())
    return ""


async def _answered(client: object, place: str) -> None:
    # No HEAD: a filter of the network says who it is only on its page.
    async with client.stream("GET", place):
        return


__all__ = ["out_of_reach", "places", "way_out"]
