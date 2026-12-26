"""``studio/gems/rhythm/plan.py``: there is always a next time."""

import random
from datetime import datetime, timezone

import pytest

from kohakuterrarium.studio.gems.record.model import Gem, GemState
from kohakuterrarium.studio.gems.record.settings import RHYTHMS, GemSettings
from kohakuterrarium.studio.gems.rhythm.plan import (
    GIVEN,
    due,
    next_morning,
    next_wake,
    waits_for,
)
from kohakuterrarium.studio.manage.record.work import STATES, WorkItem
from kohakuterrarium.utils.timing.happenings import Happening

DAY = datetime(2027, 1, 4, tzinfo=timezone.utc).timestamp()  # a Monday
HOUR, MINUTE = 3600, 60


def gem(state: dict | None = None, **settings) -> Gem:
    values = {"created": DAY, "last_wake": DAY, "last_end": DAY, "used_until": DAY}
    return Gem(
        id="r",
        name="R",
        settings=GemSettings(timezone="UTC", **settings),
        state=GemState(**{**values, **(state or {})}),
    )


def hour_of(gem: Gem, now: float, items=()) -> float:
    return (next_wake(gem, items, now).at - DAY) / HOUR


def test_every_state_has_a_next_time_not_later_than_the_next_day():
    chance = random.Random(7)
    for _ in range(4000):
        now = DAY + chance.uniform(0, 400) * 24 * HOUR

        def some(*, none: bool = True) -> float | None:
            """A time long ago, near, or absurdly far, and sometimes nothing."""
            spread = chance.choice([HOUR, 24 * HOUR, 9000 * 24 * HOUR])
            value = now + chance.uniform(-spread, spread)
            return None if none and chance.random() < 0.3 else value

        rules = [
            None,
            {"kind": "once", "at": some(none=False)},
            {"kind": "daily", "at": "08:30"},
            {"kind": "weekly", "at": "08:30", "day": chance.randrange(7)},
        ]
        items = [
            WorkItem(
                id=f"g{n}",
                what="x",
                state=chance.choice(STATES),
                wake=chance.choice(rules),
                woken_until=some(none=False),
            )
            for n in range(chance.randrange(4))
        ]
        any_gem = Gem(
            id="r",
            name="R",
            settings=GemSettings(
                timezone=chance.choice(["UTC", "Asia/Taipei", "America/New_York", ""]),
                rhythm=chance.choice(RHYTHMS),
                slots=chance.choice([[], ["23:59"], ["12:00", "03:00"]]),
                retry_minutes=chance.choice([[], [5, 30]]),
            ),
            state=GemState(
                created=some(none=False),
                last_wake=some(),
                last_end=some(),
                used_until=some(none=False),
                chosen_at=some(),
                failures=chance.randrange(6),
            ),
        )
        cause = next_wake(any_gem, items, now)
        assert cause.at <= now + 49 * HOUR
        assert cause.reason


def test_the_first_wake_is_at_once():
    new = gem({"last_wake": None, "created": DAY + 3 * HOUR})
    assert next_wake(new, [], DAY + 4 * HOUR).at == DAY + 3 * HOUR


@pytest.mark.parametrize(
    ("rhythm", "hours"),
    [("day", [9, 21]), ("patrol", [9, 13, 17, 21]), ("steady", [9, 21])],
)
def test_the_slots_of_a_rhythm(rhythm, hours):
    one, seen, now = gem(rhythm=rhythm), [], DAY
    while (cause := next_wake(one, [], now)).at < DAY + 24 * HOUR:
        now = one.state.last_wake = one.state.last_end = cause.at
        one.state.used_until = now + 15 * MINUTE
        seen.append((now - DAY) / HOUR)
    assert seen == hours


def test_the_floor_holds_when_the_slots_are_used_up():
    lost = gem({"used_until": DAY + 9000 * 24 * HOUR})
    assert hour_of(lost, DAY + HOUR) <= 24 + 21


def test_retries_after_a_failure_and_then_only_the_slots():
    end = DAY + 9 * HOUR
    state = {"last_wake": end, "last_end": end, "used_until": end + 15 * MINUTE}
    for failures, minutes in ((1, 5), (2, 30), (3, 120)):
        tried = gem({**state, "failures": failures})
        assert next_wake(tried, [], end).at == end + minutes * MINUTE
    assert hour_of(gem({**state, "failures": 4}), end) == 21


def test_what_the_user_puts_on_the_list_wakes_it_a_minute_after_the_last_change():
    now = DAY + 10 * HOUR
    state = {"last_wake": now, "last_end": now, "used_until": now + 15 * MINUTE}
    given = dict(what="x", source="user", changed_by="user")

    def when(*items: dict, **more) -> float:
        entries = [WorkItem(id=f"g{n}", **{**given, **i}) for n, i in enumerate(items)]
        cause = next_wake(gem({**state, **more}), entries, now + MINUTE)
        assert (cause.reason == GIVEN) == (cause.at < DAY + 21 * HOUR)
        return (cause.at - now) / MINUTE

    new = {"created": now + 5 * MINUTE, "changed": now + 5 * MINUTE}
    evening = 11 * 60
    assert when(new) == 6
    assert when(new, {**new, "changed": now + 8 * MINUTE}) == 9
    # Already told, taken up by the Gem, its own, finished, or with a time of its own.
    told = {"created": now, "changed": now + 5 * MINUTE}
    assert when(told) == evening
    assert when({**new, "changed_by": "gem"}) == evening
    assert when({**new, "source": "gem"}) == evening
    assert when({**new, "state": "done"}) == evening
    rule = {"wake": {"kind": "daily", "at": "21:00"}, "woken_until": now}
    assert when({**new, **rule}) == evening


def test_a_chosen_time_brings_a_wake_forward_but_not_back():
    now = DAY + 10 * HOUR
    state = {"last_wake": now, "last_end": now, "used_until": now}
    soon = gem({**state, "chosen_at": now + 40 * MINUTE, "chosen_for": "the build"})
    cause = next_wake(soon, [], now)
    assert (cause.at, cause.reason) == (
        now + 40 * MINUTE,
        "you chose this time: the build",
    )
    assert hour_of(gem({**state, "chosen_at": now + 400 * 24 * HOUR}), now) == 21
    assert next_wake(gem({**state, "chosen_at": now}), [], now).at == now + MINUTE


def test_steady_goes_on_while_something_is_open():
    now = DAY + 10 * HOUR
    state = {"last_wake": now, "last_end": now + HOUR, "used_until": now}
    steady = gem(state, rhythm="steady")
    now += 2 * HOUR
    assert hour_of(steady, now) == 21
    assert hour_of(steady, now, [WorkItem("g1", "x", state="waiting")]) == 21
    assert hour_of(steady, now, [WorkItem("g1", "x")]) == 12
    assert hour_of(gem(state), now, [WorkItem("g1", "x")]) == 21


def test_an_entry_set_shortly_after_a_wake_is_not_swallowed_by_it():
    now = DAY + 10 * HOUR
    one = gem({"last_wake": now, "last_end": now, "used_until": now + 15 * MINUTE})
    wake = {"kind": "once", "at": now + 5 * MINUTE}
    item = WorkItem("g1", "look", wake=wake, woken_until=now)
    cause = next_wake(one, [item], now)
    assert (cause.at, cause.item) == (now + 5 * MINUTE, "g1")
    item.state = "done"
    assert hour_of(one, now, [item]) == 21


@pytest.mark.parametrize(
    ("now", "quiet", "end"),
    [
        (8.5, ("22:00", "08:00"), 33),  # the day has begun, though not its first wake
        (10, ("22:00", "08:00"), 33),
        (23.5, ("22:00", "08:00"), 33),
        (1, ("22:00", "08:00"), 9),  # the night before
        (1, ("00:00", "00:00"), 33),
    ],
)
def test_a_rest_for_today_lasts_until_another_day(now, quiet, end):
    settings = gem(quiet_from=quiet[0], quiet_to=quiet[1]).settings
    assert next_morning(settings, DAY + now * HOUR) == DAY + end * HOUR


@pytest.mark.parametrize(
    ("hour", "wakes"),
    [(10, True), (10.1, True), (13, False)],
)
def test_what_happens_wakes_it_at_once_also_right_after_a_wake(hour, wakes):
    """Ten minutes after a wake no time counts, but nobody knew that this would happen."""
    now = DAY + 10 * HOUR
    state = {"last_wake": now, "last_end": now, "used_until": now + 15 * MINUTE}
    at = DAY + hour * HOUR
    told = {"source": "phone", "what": "charging", "at": at, "which": ""}
    rule = {"what": "charging", "between": ["09:00", "12:00"]}
    by_setting = gem({**state, "happened": [told]}, wakes_on=[rule])
    item = WorkItem("g1", "look", wake={"kind": "happening", **rule}, woken_until=now)
    by_entry = gem({**state, "happened": [told]})
    for one, items in ((by_setting, []), (by_entry, [item])):
        assert waits_for(Happening(**told), one.settings, items) == wakes
        assert next_wake(one, items, at).at == (at if wakes else DAY + 21 * HOUR)
    item.state = "done"
    assert not waits_for(Happening(**told), by_entry.settings, [item])


def test_rest_moves_every_cause_to_its_end():
    now = DAY + 10 * HOUR
    one = gem({"chosen_at": now + HOUR, "used_until": now, "last_wake": now})
    one.state.rest_until = next_morning(one.settings, now)
    assert one.state.rest_until == DAY + 33 * HOUR
    late = now + 6 * HOUR
    for wakes in (one, gem({"rest_until": one.state.rest_until, "last_wake": late})):
        cause = next_wake(wakes, [], late)
        assert cause.at == DAY + 33 * HOUR and cause.reason.startswith("morning")


def test_due_takes_what_follows_closely_and_not_the_floor():
    wake = {"kind": "daily", "at": "09:10"}
    items = [WorkItem("g1", "mail", wake=wake, woken_until=DAY)]
    found = due(gem(), items, DAY + 9 * HOUR)
    assert [c.item for c in found] == ["", "g1"]
    assert found[0].reason.startswith("morning")


@pytest.mark.parametrize(
    ("last", "now", "slots", "why"),
    [
        (15, 33.5, [], {"morning"}),  # a rest or a computer that was off overnight
        (8, 22, [], {"evening"}),
        # After midnight there is no evening to close; shortly before nine the day begins.
        (8, 4 * 24, [], {"time to look around"}),
        (8, 4 * 24 + 8, [], {"morning"}),
        (8, 4 * 24 + 10, [], {"morning"}),
        (8, 14, ["09:00", "13:00", "21:00"], {"time to look around"}),
        (6 * 24 + 15, 7 * 24 + 9.5, [], {"morning", "end of the week"}),
        (6 * 24 + 15, 7 * 24 + 8, [], {"morning", "end of the week"}),
        (8, 23.99, [], {"evening"}),
    ],
)
def test_of_the_times_it_missed_only_the_last_is_its_reason(last, now, slots, why):
    times = dict.fromkeys(("last_wake", "last_end", "used_until"), DAY + last * HOUR)
    wake = {"kind": "once", "at": DAY + (last + 1) * HOUR}
    item = WorkItem("g1", "mail", wake=wake, woken_until=DAY)
    found = due(gem(times, slots=slots), [item], DAY + now * HOUR)
    assert {c.reason.split(":")[0] for c in found} == {*why, "g1 is due"}


@pytest.mark.parametrize(("woke", "then"), [(80, 93), (79, 81)])
def test_a_morning_that_was_taken_along_does_not_come_again(woke, then):
    """At 08:00 it was planned; the wake at 07:00 had another reason."""
    at = DAY + woke * HOUR
    early = at if woke == 80 else None
    times = dict.fromkeys(("last_wake", "last_end", "used_until"), at)
    assert hour_of(gem({**times, "early_at": early}), at + MINUTE) == then


def test_a_clock_that_was_wrong_does_not_stop_the_life():
    ahead = DAY + 4000 * 24 * HOUR
    one = gem({"last_wake": ahead, "last_end": ahead, "used_until": ahead})
    assert next_wake(one, [], DAY + HOUR).at <= DAY + 45 * HOUR
