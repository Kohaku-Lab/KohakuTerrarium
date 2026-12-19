"""Unit tests for :mod:`kohakuterrarium.studio.attach.workspace.roots`."""

import asyncio
import os
import sys
from pathlib import Path

import pytest

from kohakuterrarium.studio.attach.workspace import roots as roots_mod
from kohakuterrarium.studio.attach.workspace.roots import BrowseRoots, assigned_roots
from tests.helpers.fake_drives import FakeDrives
from tests.helpers.waiting import wait_until


def _letters(roots: list[Path]) -> list[str]:
    return [str(root)[0] for root in roots]


class TestAssignedRoots:
    def test_windows_lists_assigned_letters_without_looking_at_them(self):
        with FakeDrives("CZ", empty="A", stuck="X") as drives:
            assert _letters(assigned_roots()) == ["A", "C", "X", "Z"]
            assert drives.looks == []

    def test_posix_has_one_root(self, monkeypatch):
        monkeypatch.setattr(sys, "platform", "linux")
        assert assigned_roots() == [Path("/")]

    @pytest.mark.skipif(sys.platform != "win32", reason="asks Windows itself")
    def test_real_windows_reports_the_system_drive(self):
        system_drive = Path(sys.executable).anchor
        assert Path(system_drive) in assigned_roots()


class TestBrowseRoots:
    async def test_lists_this_machine(self):
        listed = await BrowseRoots().refresh()
        assert Path(Path.cwd().anchor) in listed

    async def test_empty_drive_is_left_out_once_looked_at(self):
        with FakeDrives("CD", empty="E"):
            roots = BrowseRoots()
            assert _letters(roots.known()) == ["C", "D", "E"]
            assert _letters(await roots.refresh()) == ["C", "D"]
            assert _letters(roots.known()) == ["C", "D"]

    async def test_refresh_notices_a_medium_and_an_unplugged_drive(self):
        with FakeDrives("CD", empty="E") as drives:
            roots = BrowseRoots()
            await roots.refresh()
            drives.present = "CE"
            assert _letters(await roots.refresh()) == ["C", "E"]

    async def test_stuck_drive_is_listed_and_neither_asked_nor_awaited_again(
        self, monkeypatch
    ):
        with FakeDrives("CD", stuck="X") as drives:
            roots = BrowseRoots()
            monkeypatch.setattr(roots_mod, "ANSWER_WAIT", 0.05)
            assert _letters(await roots.refresh()) == ["C", "D", "X"]
            monkeypatch.setattr(roots_mod, "ANSWER_WAIT", 60.0)
            assert _letters(await roots.refresh()) == ["C", "D", "X"]
            assert drives.still_stuck
            assert drives.looks.count("X") == 1
            assert drives.looks.count("C") == 2

    async def test_listings_that_overlap_each_keep_their_own_answers(self, monkeypatch):
        with FakeDrives("C", empty="E", stuck="X") as drives:
            roots = BrowseRoots()
            monkeypatch.setattr(roots_mod, "ANSWER_WAIT", 1.0)
            first = asyncio.create_task(roots.refresh())
            await wait_until(lambda: roots.known() == [Path("C:/"), Path("X:/")])
            drives.stuck = "EX"
            monkeypatch.setattr(roots_mod, "ANSWER_WAIT", 60.0)
            second = asyncio.create_task(roots.refresh())
            await wait_until(lambda: drives.looks.count("E") == 2)
            assert _letters(await first) == ["C", "X"]
            assert drives.still_stuck
            second.cancel()
            await asyncio.gather(second, return_exceptions=True)

    async def test_stuck_drive_gets_no_extra_time_from_a_later_look_at_others(
        self, monkeypatch
    ):
        with FakeDrives("C", stuck="X") as drives:
            roots = BrowseRoots()
            monkeypatch.setattr(roots_mod, "ANSWER_WAIT", 1.0)
            first = asyncio.create_task(roots.refresh())
            await wait_until(lambda: "X" in drives.looks)
            monkeypatch.setattr(roots_mod, "ANSWER_WAIT", 60.0)
            assert _letters(await roots.refresh()) == ["C", "X"]
            assert drives.still_stuck
            await first

    async def test_a_failed_probe_leaves_the_drive_listed_and_is_tried_again(
        self, monkeypatch
    ):
        real_isdir = os.path.isdir
        failing = {"Y": True}

        def probe(root):
            if os.fspath(root).upper().startswith("Y:"):
                if failing["Y"]:
                    raise OSError("device not ready")
                return False
            return real_isdir(root)

        monkeypatch.setattr(
            roots_mod, "assigned_roots", lambda: [Path("C:/"), Path("Y:/")]
        )
        monkeypatch.setattr(roots_mod.os.path, "isdir", probe)
        monkeypatch.setattr(roots_mod, "ANSWER_WAIT", 1.0)
        roots = BrowseRoots()
        assert _letters(await roots.refresh()) == ["C", "Y"]
        await wait_until(lambda: roots._looks[Path("Y:/")].answer.done())
        assert _letters(roots.known()) == ["C", "Y"]

        failing["Y"] = False
        assert _letters(await roots.refresh()) == ["C"]
        await wait_until(lambda: roots._looks[Path("Y:/")].answer.done())
        assert _letters(roots.known()) == ["C"]
