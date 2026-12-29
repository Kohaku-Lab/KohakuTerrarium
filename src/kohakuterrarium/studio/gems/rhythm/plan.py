"""The next wake-up of a Gem, computed from what is stored.

There is one in every state: a time on the day after the last wake always counts,
so nothing that is missing, failed or far away can leave a Gem without a next time.
"""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from datetime import timedelta, tzinfo
from itertools import islice

from kohakuterrarium.studio.gems.record.model import Gem
from kohakuterrarium.studio.gems.record.settings import GemSettings
from kohakuterrarium.studio.gems.rhythm.times import (
    HAPPENING,
    days_from,
    in_window,
    local,
    next_by_rule,
    next_clock_time,
    on_day,
    zone_of,
)
from kohakuterrarium.studio.manage.record.work import WorkItem
from kohakuterrarium.utils.timing.happenings import Happening, fits

SLOTS = {
    "day": ("09:00", "21:00"),
    "patrol": ("09:00", "13:00", "17:00", "21:00"),
    "steady": ("09:00", "21:00"),
}
MORNING = "morning: plan your day"
EVENING = "evening: close your day"
WEEK = "end of the week: look back at it"
LOOK = "time to look around"
FLOOR = "a new day"
FIRST = "your first wake-up"
RETRY = "again, because the last wake did not finish"
STEADY = "your list has open entries"
GIVEN = "the user put something new on your list"
NO_REASON = "no reason noted"
CHOSEN = "you chose this time: "
DUE = " is due: "
HAPPENED = "it happened: "
SHORTEST_PAUSE_S = 60
# So long after the last change, several entries wake it once.
GIVEN_AFTER_S = 60
# A time of day that comes later than this was missed. So shortly before the first one of
# a day it takes that along, and after midnight it is none of its day any more.
EARLY_S = 2 * 3600


@dataclass(frozen=True)
class Cause:
    """One thing that wakes a Gem at a time."""

    at: float
    reason: str
    item: str = ""
    # The time of day of the rhythm it is, if it is one.
    slot: str = ""
    # Whether that time is still ahead and a missed one takes it along.
    early: bool = False


def slot_times(settings: GemSettings) -> tuple[str, ...]:
    """The times of day of the rhythm, in order; never empty."""
    return tuple(sorted(set(settings.slots))) or SLOTS[settings.rhythm]


def causes(gem: Gem, items: Iterable[WorkItem], now: float) -> Iterator[Cause]:
    """Everything that is going to wake ``gem``, in no order; never nothing."""
    state, settings = gem.state, gem.settings
    zone = zone_of(settings.timezone)
    if state.last_wake is None:
        yield Cause(min(state.created or now, now), FIRST)
        return
    # A clock that once showed a later time must not put the next wake-up there.
    last_wake = min(state.last_wake, now)
    last_end = min(max(state.last_end or last_wake, last_wake), now)
    latest = now + settings.merge_minutes * 60
    used = min(state.used_until, latest)

    tomorrow = next(islice(days_from(last_wake, zone), 1, None))
    yield Cause(on_day(tomorrow, slot_times(settings)[-1], zone), FLOOR)
    yield from _slots(settings, used, state.early_at)
    if 0 < state.failures <= len(settings.retry_minutes):
        pause = settings.retry_minutes[state.failures - 1] * 60
        yield Cause(last_end + pause, RETRY)
    if state.chosen_at is not None:
        at = max(state.chosen_at, last_wake + SHORTEST_PAUSE_S)
        yield Cause(at, CHOSEN + (state.chosen_for or NO_REASON))
    items = list(items)
    given = [item.changed for item in items if _is_given(item, last_wake)]
    if given:
        yield Cause(max(given) + GIVEN_AFTER_S, GIVEN)
    for told in state.happened:
        yield from _of_happening(Happening(**told), settings, items, now)
    steady = settings.rhythm == "steady"
    for item in items:
        if not item.is_open:
            continue
        if steady and item.state != "waiting" and not item.wake:
            steady = False
            yield Cause(last_end + settings.steady_minutes * 60, STEADY)
        if not item.wake:
            continue
        at = next_by_rule(item.wake, min(item.woken_until, latest), zone)
        if at is not None:
            yield Cause(at, item.id + DUE + item.what, item.id)


def waits_for(
    happening: Happening, settings: GemSettings, items: Iterable[WorkItem]
) -> bool:
    """Whether it would wake a Gem with these settings and this list."""
    return any(_of_happening(happening, settings, items, happening.at))


def _of_happening(
    happening: Happening, settings: GemSettings, items: Iterable[WorkItem], now: float
) -> Iterator[Cause]:
    """What it wakes a Gem for: its settings name it, or open entries of the list do."""
    zone = zone_of(settings.timezone)
    # The clock of the device may be ahead.
    at, reason = min(happening.at, now), HAPPENED + happening.said(zone)
    if any(fits(rule, happening, zone) for rule in settings.wakes_on):
        yield Cause(at, reason)
    for item in items:
        if not item.is_open or (item.wake or {}).get("kind") != HAPPENING:
            continue
        if fits(item.wake, happening, zone):
            yield Cause(at, f"{reason}, so {item.id}{DUE}{item.what}", item.id)


def _is_given(item: WorkItem, last_wake: float) -> bool:
    """Whether the user wrote it down since then, and nobody took it up yet."""
    by_user = item.source == item.changed_by == "user"
    return by_user and item.is_open and not item.wake and item.created > last_wake


def next_wake(gem: Gem, items: Iterable[WorkItem], now: float) -> Cause:
    """The next cause; while the Gem rests, not before the end of the rest."""
    items = list(items)
    first = min(causes(gem, items, now), key=lambda cause: cause.at)
    rest = gem.state.rest_until
    if rest is not None and first.at < rest:
        over = [cause for cause in due(gem, items, rest) if cause.at <= rest]
        last = (over or [first])[-1]
        return Cause(rest, last.reason, last.item)
    return first


def next_morning(settings: GemSettings, now: float) -> float:
    """When the next day of a Gem begins: the end of a rest.

    A day has begun once the quiet hours are over, also before its first wake.
    """
    zone, first = zone_of(settings.timezone), slot_times(settings)[0]
    morning = next_clock_time(first, now, zone)
    begun = not in_window(now, settings.quiet_from, settings.quiet_to, zone)
    if begun and local(morning, zone).date() == local(now, zone).date():
        return next_clock_time(first, morning, zone)
    return morning


def _is_early(settings: GemSettings, now: float) -> bool:
    """Whether the first time of a day comes soon, but not at once."""
    zone = zone_of(settings.timezone)
    ahead = next_clock_time(slot_times(settings)[0], now, zone) - now
    return settings.merge_minutes * 60 < ahead <= EARLY_S


def _is_of_a_day_before(at: float, now: float, zone: tzinfo | None) -> bool:
    return local(at, zone).date() < local(now, zone).date()


def due(gem: Gem, items: Iterable[WorkItem], now: float) -> list[Cause]:
    """What one wake at ``now`` takes care of, with what would follow it closely.

    Of several times of day only the one that came last counts, and the end of a week.
    """
    until = now + gem.settings.merge_minutes * 60
    found = [cause for cause in causes(gem, items, now) if cause.at <= until]
    zone = zone_of(gem.settings.timezone)
    slots = {cause.slot for cause in found if cause.slot}
    last = max(slots, key=lambda slot: _last_time(slot, until, zone), default="")
    found = [c for c in found if c.slot in ("", last) or c.reason == WEEK]
    came = _last_time(last, until, zone) if last else now
    missed = now - came > EARLY_S
    if missed and _is_early(gem.settings, now):
        first = slot_times(gem.settings)[0]
        since = min(c.at for c in found if c.slot)
        found = [c for c in found if not c.slot or c.reason == WEEK]
        found.append(Cause(since, MORNING, slot=first, early=True))
    elif missed and _is_of_a_day_before(came, now, zone):
        # No day of its own is to be closed or planned any more.
        found = [
            replace(c, reason=LOOK) if c.reason in (MORNING, EVENING) else c
            for c in found
        ]
    if len(found) > 1:
        found = [c for c in found if c.reason != FLOOR] or found
    return sorted(found, key=lambda cause: cause.at)


def _slots(
    settings: GemSettings, used: float, early_at: float | None
) -> Iterator[Cause]:
    """The next slot of each time of day; one that was taken along early is over."""
    zone = zone_of(settings.timezone)
    times = slot_times(settings)
    for clock_time in times:
        rule = {"kind": "daily", "at": clock_time}
        at = next_by_rule(rule, used, zone)
        if clock_time == times[0] and early_at is not None:
            if 0 <= at - early_at <= EARLY_S:
                at = next_by_rule(rule, at, zone)
        reason = LOOK
        if clock_time == times[0]:
            reason = MORNING
        elif clock_time == times[-1]:
            reason = WEEK if local(at, zone).weekday() == 6 else EVENING
        yield Cause(at, reason, slot=clock_time)


def _last_time(clock_time: str, until: float, zone: tzinfo | None) -> float:
    """When the clock showed that time last, up to ``until``."""
    day = local(until, zone).date()
    at = on_day(day, clock_time, zone)
    return at if at <= until else on_day(day - timedelta(days=1), clock_time, zone)


__all__ = [
    "Cause",
    "SLOTS",
    "causes",
    "due",
    "next_morning",
    "next_wake",
    "slot_times",
    "waits_for",
]
