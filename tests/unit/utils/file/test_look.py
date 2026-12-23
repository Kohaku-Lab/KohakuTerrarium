"""Unit tests for :mod:`kohakuterrarium.utils.file.look`."""

import asyncio
import os

from kohakuterrarium.utils.file import look as look_mod
from kohakuterrarium.utils.file.look import (
    Look,
    file_key,
    is_dir,
    once,
    one_look,
    stat_of,
)


class _Finder:
    def __init__(self):
        self.calls = 0

    def __call__(self):
        self.calls += 1
        return self.calls


def test_a_block_asks_once_and_the_next_one_asks_again():
    find = _Finder()
    with one_look():
        assert [once("a", find), once("a", find)] == [1, 1]
        with one_look():
            assert once("a", find) == 1
        assert once("a", find) == 1
        assert once("b", find) == 2
    with one_look():
        assert once("a", find) == 3
    assert [once("a", find), once("a", find)] == [4, 5]


def test_a_file_that_appears_is_seen_by_the_next_block(tmp_path):
    path, folder = tmp_path / "a", tmp_path / "f"
    with one_look():
        assert stat_of(path) is None and not is_dir(folder)
        path.write_text("abc")
        folder.mkdir()
        assert stat_of(path) is None and not is_dir(folder)
    assert stat_of(path).st_size == 3 and is_dir(folder)
    assert stat_of(path / "below") is None


def test_file_key_is_one_per_file_and_leaves_case_to_the_platform(
    tmp_path, monkeypatch
):
    assert file_key(tmp_path / "x" / ".." / "a") == file_key(str(tmp_path / "a"))
    assert file_key(tmp_path / "a") == os.path.normcase((tmp_path / "a").resolve())
    monkeypatch.setattr(look_mod.os.path, "normcase", lambda value: value)
    assert file_key(tmp_path / "CaseSensitive") != file_key(tmp_path / "casesensitive")


async def test_a_task_that_outlives_its_block_looks_afresh():
    find, go = _Finder(), asyncio.Event()

    async def later():
        await go.wait()
        return [once("a", find), once("a", find)]

    with one_look():
        assert once("a", find) == 1
        task = asyncio.create_task(later())
    go.set()
    assert await task == [2, 3]


async def test_tasks_with_one_shared_look_see_the_same():
    find, shared = _Finder(), Look()

    async def reading():
        with one_look(shared):
            await asyncio.sleep(0)
            return await asyncio.to_thread(once, "a", find)

    assert set(await asyncio.gather(reading(), reading())) == {1}
    assert await reading() == 2
