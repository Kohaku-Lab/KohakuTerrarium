"""Readings of the open conversations that overlap."""

import asyncio
import math

from kohakuterrarium.api.routes.persistence.lists.open_list import OpenList
from kohakuterrarium.utils.file.look import Look, is_dir, one_look
from kohakuterrarium.utils.timing.found_at import moment, reading


def _row(name, **more):
    return {"id": name, "title": name, **more}


async def test_who_asks_while_it_is_read_shares_the_next_reading():
    """Each caller hears what was so when it asked; ten callers cost two readings."""
    state, readings, go_on = ["a"], [], asyncio.Event()

    async def read():
        found = [_row(name) for name in state]
        readings.append(found)
        await go_on.wait()
        return found

    opened = OpenList()
    first = asyncio.create_task(opened.refresh(read))
    while not readings:
        await asyncio.sleep(0)
    state.append("b")
    others = [asyncio.create_task(opened.refresh(read)) for _ in range(9)]
    await asyncio.sleep(0)
    go_on.set()
    await asyncio.gather(first, *others)
    assert [row["id"] for row in opened.since("")["rows"]] == ["a", "b"]
    assert len(readings) == 2


async def test_a_shared_reading_looks_at_the_disk_itself(tmp_path):
    """It is told as of its own moment, not as of what the first who asked had seen."""
    folder, go_on, opened = tmp_path / "work", asyncio.Event(), OpenList()
    folder.mkdir()

    async def read():
        return [_row("a", there=is_dir(folder))]

    async def read_slowly():
        await go_on.wait()
        return await read()

    async def ask_after_a_look():
        with one_look(Look()):
            assert is_dir(folder)
            await opened.refresh(read)

    before = asyncio.create_task(opened.refresh(read_slowly))
    await asyncio.sleep(0)
    first = asyncio.create_task(ask_after_a_look())
    await asyncio.sleep(0)
    folder.rmdir()
    gone_at = moment()
    with reading() as this:
        second = asyncio.create_task(opened.refresh(read))
        await asyncio.sleep(0)
        go_on.set()
        await asyncio.gather(before, first, second)
    assert opened.rows == [_row("a", there=False)]
    assert gone_at <= this.as_of < math.inf


async def test_a_reading_that_failed_is_told_and_the_next_one_goes_on():
    async def fails():
        raise OSError("locked")

    async def read():
        return [_row("a")]

    opened = OpenList()
    failed = await asyncio.gather(opened.refresh(fails), return_exceptions=True)
    assert isinstance(failed[0], OSError)
    await opened.refresh(read)
    assert opened.since("")["rows"] == [_row("a")]


def test_an_overtaken_reading_and_the_clock_are_no_news():
    opened = OpenList()
    early, late = opened.begin(), opened.begin()
    opened.take([_row("a", turn={"state": "running", "now": 1})], late)
    mark = opened.mark
    opened.take([], early)
    opened.take([_row("a", turn={"state": "running", "now": 2})], opened.begin())
    assert opened.mark == mark
    assert not opened.is_behind(mark)
    opened.take([_row("a", turn={"state": "idle", "now": 3})], opened.begin())
    assert opened.is_behind(mark)
    assert opened.since(mark)["rows"][0]["turn"]["state"] == "idle"


def test_a_row_that_ends_and_comes_back_is_there():
    opened = OpenList()
    opened.take([_row("a"), _row("b")], opened.begin())
    before = opened.mark
    opened.take([_row("a")], opened.begin())
    between = opened.mark
    assert opened.since(before)["gone"] == ["b"]
    opened.take([_row("a"), _row("b")], opened.begin())
    for mark in (before, between):
        answer = opened.since(mark)
        assert ([row["id"] for row in answer["rows"]], answer["gone"]) == (["b"], [])


def test_a_mark_from_before_very_many_endings_gets_the_whole_list():
    opened = OpenList()
    opened.take([_row(str(number)) for number in range(1500)], opened.begin())
    old = opened.mark
    opened.take([_row("0")], opened.begin())
    answer = opened.since(old)
    assert (answer["whole"], answer["gone"]) == (True, [])
    assert [row["id"] for row in answer["rows"]] == ["0"]
