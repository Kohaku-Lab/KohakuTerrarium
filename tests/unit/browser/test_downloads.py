"""``browser.downloads``: safe names, free paths, and what refuses or bounds a download."""

import asyncio
import os
from pathlib import Path

import pytest

from kohakuterrarium.browser import downloads as downloads_module
from kohakuterrarium.browser.downloads import (
    MAX_NAME_CHARS,
    Downloads,
    reserve_path,
    safe_filename,
)
from tests.helpers.browser_driver import ScriptedDownload


@pytest.mark.parametrize(
    "suggested,expected",
    [
        ("report.csv", "report.csv"),
        ("../../etc/passwd", "passwd"),
        ("..\\..\\boot.ini", "boot.ini"),
        ("C:\\Windows\\evil.exe", "evil.exe"),
        ('a<b>c:d"e|f?g*h.txt', "a_b_c_d_e_f_g_h.txt"),
        ("line\nbreak\x00.txt", "line_break_.txt"),
        ("...", "download"),
        ("", "download"),
        (".bashrc", "bashrc"),
        ("CON", "download_CON"),
        ("nul.txt", "download_nul.txt"),
        ("trailing. ", "trailing"),
        ("x" * 500 + ".pdf", "x" * (MAX_NAME_CHARS - 4) + ".pdf"),
        ("y" * 300 + "." + "z" * 40, "y" * MAX_NAME_CHARS),
    ],
    ids=lambda value: ascii(value)[1:20],
)
def test_safe_filename(suggested, expected):
    assert safe_filename(suggested) == expected


class TestFreePath:
    def test_it_never_overwrites(self, tmp_path):
        folder = tmp_path / "new" / "dir"
        first = reserve_path(folder, "a.txt")
        first.write_text("keep")
        names = [reserve_path(folder, "a.txt").name for _ in range(2)]
        assert names == ["a (2).txt", "a (3).txt"] and first.read_text() == "keep"

    def test_it_probes_a_bounded_number_of_names(self, tmp_path, monkeypatch):
        for number in range(1, 200):
            name = "a.txt" if number == 1 else f"a ({number}).txt"
            (tmp_path / name).write_text("x")
        attempts, real = [], downloads_module._create
        monkeypatch.setattr(
            downloads_module, "_create", lambda p: attempts.append(p) or real(p)
        )
        path = reserve_path(tmp_path, "a.txt")
        assert path.read_text() == "" and len(attempts) <= 8
        assert path.name.startswith("a-") and path.suffix == ".txt"
        monkeypatch.setattr(downloads_module, "_create", lambda path: False)
        with pytest.raises(FileExistsError, match="no free file name"):
            reserve_path(tmp_path, "a.txt")


async def save(downloads: Downloads, *items: ScriptedDownload):
    """Start ``items``, wait for all, and return ``(saved names, {name: reason})``."""
    for item in items:
        downloads.start(item)
    await downloads.wait(10.0)
    await asyncio.sleep(0.01)
    assert downloads.in_progress() == []
    finished, failed = downloads.drain()
    assert downloads.drain() == ([], [])
    return [Path(path).name for _, path in finished], dict(failed)


def files(folder: Path) -> list[str]:
    return sorted(path.name for path in folder.iterdir())


class SlowDownload(ScriptedDownload):
    async def save_as(self, path):
        await asyncio.Event().wait()


class TestSaving:
    async def test_every_download_is_saved_or_fails_with_its_reason(self, tmp_path):
        broken = ScriptedDownload("bad.bin", error="disk full")
        two = [ScriptedDownload("a.csv", b"1"), ScriptedDownload("a.csv", b"2")]
        saved, failed = await save(Downloads(tmp_path), *two, broken)
        assert sorted(saved) == files(tmp_path) == ["a (2).csv", "a.csv"]
        assert failed == {"bad.bin": "disk full"}
        assert (tmp_path / "a.csv").read_bytes() == b"1"

    async def test_one_that_takes_too_long_is_cancelled_and_removed(self, tmp_path):
        downloads = Downloads(tmp_path, save_timeout=0.05)
        item = SlowDownload("slow.bin")
        downloads.start(item)
        await downloads.wait(0.01)
        assert downloads.in_progress() == ["slow.bin"]
        assert await save(downloads) == ([], {"slow.bin": "timed out after 0.05 s"})
        assert item.cancelled and files(tmp_path) == []

    async def test_a_clear_ends_what_is_in_progress(self, tmp_path):
        downloads = Downloads(tmp_path)
        downloads.start(SlowDownload("slow.bin"))
        await asyncio.sleep(0.01)
        downloads.clear()
        assert await save(downloads) == ([], {})
        assert files(tmp_path) == []

    async def test_the_directory_is_read_when_a_download_starts(self, tmp_path):
        current = [tmp_path / "first"]
        downloads = Downloads(lambda: current[0])
        await save(downloads, ScriptedDownload("a.bin"))
        current[0] = tmp_path / "second"
        await save(downloads, ScriptedDownload("b.bin"))
        assert files(tmp_path / "first") == ["a.bin"]
        assert files(tmp_path / "second") == ["b.bin"]

    async def test_a_cancel_that_fails_and_a_file_that_vanished_are_survived(
        self, tmp_path
    ):
        class Stubborn(ScriptedDownload):
            async def cancel(self):
                raise RuntimeError("cannot cancel")

        class Vanishing(ScriptedDownload):
            async def save_as(self, path):
                await super().save_as(path)
                os.remove(path)

        downloads = Downloads(tmp_path, max_count=1, max_bytes=10)
        gone, extra = Vanishing("gone.bin", b"1" * 50), Stubborn("extra.bin")
        saved, failed = await save(downloads, gone, extra)
        assert saved == ["gone.bin"] and list(failed) == ["extra.bin"]


TOO_MANY = "refused: the limit of 2 downloads per session"
TOO_BIG = "refused: over the 10-byte total download limit"
NO_FOLDER = "refused: this browser session keeps no downloads"
POLICY = "refused by the file-write policy: "


class TestRefusals:
    async def test_the_caps_hold_for_the_session_across_a_relaunch(self, tmp_path):
        downloads = Downloads(tmp_path, max_count=2, max_bytes=10)
        assert await save(downloads, ScriptedDownload("small.bin", b"12345")) == (
            ["small.bin"],
            {},
        )
        downloads.clear()
        big = ScriptedDownload("nine.bin", b"123456789")
        assert await save(downloads, big) == ([], {"nine.bin": TOO_BIG})
        third = ScriptedDownload("third.bin")
        assert await save(downloads, third) == ([], {"third.bin": TOO_MANY})
        assert third.cancelled and third.saved_to is None
        assert files(tmp_path) == ["small.bin"]

    async def test_the_write_check_is_asked_before_the_folder_is_made(self, tmp_path):
        target, asked = tmp_path / "downloads", []

        def refuse(path):
            asked.append(path)
            return "fs_write=deny"

        item = ScriptedDownload("report.csv")
        result = await save(Downloads(target, write_check=refuse), item)
        assert result == ([], {"report.csv": POLICY + "fs_write=deny"})
        assert item.cancelled and item.saved_to is None
        assert asked == [target] and not target.exists()

    async def test_the_write_check_is_asked_for_every_name_before_it_is_made(
        self, tmp_path
    ):
        (tmp_path / "a.txt").write_text("taken")
        asked = []

        def check(path):
            asked.append(path.name)
            return "path is denied" if path.name == "a (2).txt" else None

        downloads = Downloads(tmp_path, write_check=check)
        result = await save(downloads, ScriptedDownload("a.txt"))
        assert result == ([], {"a.txt": POLICY + "path is denied"})
        assert asked == [tmp_path.name, "a.txt", "a (2).txt"]
        assert files(tmp_path) == ["a.txt"]
        assert (await save(downloads, ScriptedDownload("b.txt")))[0] == ["b.txt"]

    async def test_a_write_check_that_raises_refuses(self, tmp_path):
        def broken(path):
            raise RuntimeError("policy gone")

        downloads = Downloads(tmp_path / "d", write_check=broken)
        _, failed = await save(downloads, ScriptedDownload("x.bin"))
        assert failed == {"x.bin": POLICY + "the check failed (RuntimeError)"}
        assert not (tmp_path / "d").exists()

    @pytest.mark.parametrize("folder", [False, True])
    async def test_no_folder_comes_before_the_count_and_that_before_the_policy(
        self, tmp_path, monkeypatch, folder
    ):
        monkeypatch.chdir(tmp_path)
        asked = []

        def refuse(path):
            asked.append(path.name)
            return "denied"

        downloads = Downloads(
            tmp_path if folder else None, max_count=2, write_check=refuse
        )
        items = [ScriptedDownload(name) for name in ("a", "b", "c")]
        saved, failed = await save(downloads, *items)
        if folder:
            assert failed == {
                "a": POLICY + "denied",
                "b": POLICY + "denied",
                "c": TOO_MANY,
            }
            assert "c" not in asked
        else:
            assert failed == dict.fromkeys("abc", NO_FOLDER) and asked == []
        assert saved == [] and files(tmp_path) == []
        assert all(item.cancelled and item.saved_to is None for item in items)
