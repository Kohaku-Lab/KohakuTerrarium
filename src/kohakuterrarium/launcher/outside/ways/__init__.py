"""The ways to what KT downloads, for the launcher and all above it.

``table`` says where else there is something, ``remembered`` which way was good on this
network and ``watch`` how fast one is. :func:`ways_to` puts them together with what the user
chose: a network on which the first way is good notices nothing of the others.
"""

from kohakuterrarium.launcher import settings
from kohakuterrarium.launcher.outside.chosen import CHINA, OFFICIAL
from kohakuterrarium.launcher.outside.ways.remembered import good_way, remember
from kohakuterrarium.launcher.outside.ways.table import (
    WAYS,
    host_of,
    is_ours,
    others_of,
    start_of,
)

_from: dict[str, str] = {}


def ways_to(url: str, *, checked: bool) -> list[str]:
    """The addresses to ask for ``url``, the first one first; asks nobody itself.

    ``checked``: the caller compares what comes with a checksum it has from KT. Without
    one only KT's own address stands beside the first one, and the user's.
    """
    sources = settings.sources()
    own = [
        address + url.removeprefix(start)
        for start, address in sorted(sources.own.items(), key=lambda one: -len(one[0]))
        if url.startswith(start)
    ]
    start = start_of(url)
    if not start or sources.kind == OFFICIAL:
        return list(dict.fromkeys([*own, url]))
    rest = url.removeprefix(start)
    others = [other + rest for other in others_of(url) if checked or is_ours(other)]
    in_turn = [*others, url] if sources.kind == CHINA else [url, *others]
    if (good := good_way(start)) and good + rest in in_turn:
        in_turn.insert(0, good + rest)
    return list(dict.fromkeys([*own, *in_turn]))


def came_from(url: str, way: str) -> None:
    """Note that ``way`` was good for ``url``."""
    _from[url] = way
    start = start_of(url)
    if not start:
        return
    rest = url.removeprefix(start)
    if way == url or way in [other + rest for other in WAYS[start]]:
        remember(start, way.removesuffix(rest) if rest else way)


def elsewhere(url: str) -> str:
    """The host that ``url`` came from, or comes from now, when it is not its own."""
    way = _from.get(url, url)
    return "" if way == url else host_of(way)


def goes_by(url: str, way: str) -> None:
    """Note that ``url`` is being fetched by ``way``, for :func:`elsewhere`."""
    _from[url] = way


__all__ = ["came_from", "elsewhere", "goes_by", "ways_to"]
