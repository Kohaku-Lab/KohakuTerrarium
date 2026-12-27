"""The part of ``kt doctor`` that measures the places KT downloads from."""

from kohakuterrarium.cli.words import say
from kohakuterrarium.launcher import settings
from kohakuterrarium.launcher.outside.ways import ways_to
from kohakuterrarium.launcher.outside.ways.table import (
    SOURCES,
    Source,
    host_of,
)
from kohakuterrarium.launcher.outside.ways.watch import CRAWL, Sample, samples_of
from kohakuterrarium.packages.manifest import own_index
from kohakuterrarium.packages.marketplace.marketplace import list_sources

_SMALL = 100_000
_MB = 1_000_000


def speed_lines() -> list[str]:
    """One line for all that is fast, one for each place that is not, with the speed of
    the others there; blocks for up to twenty seconds."""
    ways = {one: ways_to(one.sample, checked=True) for one in _in_use()}
    first = samples_of([places[0] for places in ways.values()])
    slow = [one for one, places in ways.items() if first[places[0]].speed < CRAWL]
    more = samples_of([way for one in slow for way in ways[one][1:]])
    good = [
        f"{say(one.name)} {_told(first[places[0]])}"
        for one, places in ways.items()
        if one not in slow
    ]
    lines = [f"{say('downloads')}: {' · '.join(good)}"] if good else []
    for one in slow:
        for place in ways[one]:
            found = _told((first | more)[place])
            line = "{name}: {host} {speed}"
            lines.append(
                say(line, name=say(one.name), host=host_of(place), speed=found)
            )
    if any(more[way].speed >= CRAWL for way in more):
        lines.append(
            say(
                "KT takes a faster mirror by itself. To choose: kt config downloads set "
                "kind china (mirrors in mainland China first)"
            )
        )
    return lines


def _in_use() -> list[Source]:
    """The places that no setting of the user replaces."""
    feed = settings.load().feed
    replaced = {
        "libraries": bool(own_index()),
        "releases": feed.kind == "custom" and bool(feed.url),
        "market": not any(
            one.url.startswith(source.start)
            for source in SOURCES
            for one in list_sources()
            if source.name == "market"
        ),
    }
    return [one for one in SOURCES if not replaced.get(one.name)]


def _told(sample: Sample) -> str:
    if not sample.size:
        return say("not reached")
    if sample.speed < CRAWL:
        return f"{sample.speed / 1000:,.0f} KB/s"
    if sample.size < _SMALL:
        return say("it answers")
    return f"{sample.speed / _MB:,.1f} MB/s"


__all__ = ["speed_lines"]
