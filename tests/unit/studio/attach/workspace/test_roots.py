"""The drives that a folder browser starts from; one that does not answer holds up nobody."""

import os
from pathlib import Path

from kohakuterrarium.studio.attach.workspace import roots as roots_mod
from kohakuterrarium.studio.attach.workspace.roots import BrowseRoots
from tests.helpers.system.fake_drives import FakeDrives
from tests.helpers.waiting import wait_until


def _letters(roots: list[Path]) -> list[str]:
    return [str(root)[0] for root in roots]


class TestBrowseRoots:
    async def test_empty_drive_is_left_out_once_looked_at(self):
        with FakeDrives("CD", empty="E") as drives:
            roots = BrowseRoots()
            assert _letters(roots.known()) == ["C", "D", "E"]
            assert drives.looks == []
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

    async def test_a_failed_probe_leaves_the_drive_listed_and_is_tried_again(
        self, monkeypatch
    ):
        failing = {"Y": True}

        def probe(root):
            if os.fspath(root).upper().startswith("Y:"):
                if failing["Y"]:
                    raise OSError("device not ready")
                return False
            return True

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
