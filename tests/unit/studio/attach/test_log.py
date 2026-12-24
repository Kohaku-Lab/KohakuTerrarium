"""Unit tests for ``studio/attach/log.py``."""

import asyncio
import os
import sys
from datetime import datetime

import pytest

from kohakuterrarium.studio.attach import log as log_mod
from kohakuterrarium.studio.attach.log import follow_logs

pytestmark = pytest.mark.timeout(20)


class _Page:
    """Takes the frames of a stream, and leaves when there is nothing more to read."""

    def __init__(self, monkeypatch, *then):
        self.frames = []
        self._then = list(then)
        monkeypatch.setattr(log_mod.asyncio, "sleep", self._idle)

    async def _idle(self, _seconds):
        if not self._then:
            raise asyncio.CancelledError
        self._then.pop(0)()

    async def send(self, frame):
        self.frames.append(frame)

    async def reads(self, *files):
        with pytest.raises(asyncio.CancelledError):
            await follow_logs(lambda: files, self.send)
        return [(f["source"], f["text"]) for f in self.frames if f["type"] == "line"]


def _write(path, *lines, ends="2026-05-05 12:00:00", mode="w"):
    with open(path, mode, encoding="utf-8") as file:
        file.write("".join(f"{line}\n" for line in lines))
    at = datetime.fromisoformat(ends).timestamp()
    os.utime(path, (at, at))


def _line(clock, text):
    return f"[{clock}] [mod] [INFO] {text}"


async def test_two_files_are_one_stream_in_order_of_time(tmp_path, monkeypatch):
    server, node = tmp_path / "server.log", tmp_path / "node.log"
    _write(server, _line("11:59:01", "a"), "", _line("11:59:05", "d"))
    # What follows a line without a time of its own stays with it.
    _write(
        node, _line("11:59:03", "b"), "Traceback", "  File x", _line("11:59:09", "e")
    )
    later = _line("12:00:01", "f")
    page = _Page(monkeypatch, lambda: _write(server, later, mode="a"))
    assert await page.reads(("server", server), ("creatures", node)) == [
        ("server", "a"),
        ("creatures", "b"),
        ("creatures", "Traceback"),
        ("creatures", "  File x"),
        ("server", "d"),
        ("creatures", "e"),
        ("server", "f"),
    ]
    metas = [frame for frame in page.frames if frame["type"] == "meta"]
    assert [frame["path"] for frame in metas] == [str(server), str(node)]


async def test_the_evening_before_comes_before_the_night(tmp_path, monkeypatch):
    server, node = tmp_path / "server.log", tmp_path / "node.log"
    night = "2026-05-06 00:00:09"
    _write(server, _line("23:59:58", "a"), _line("00:00:03", "c"), ends=night)
    # This one wrote nothing since midnight.
    _write(node, _line("23:59:59", "b"), ends="2026-05-05 23:59:59")
    found = await page_reads(monkeypatch, server, node)
    assert [text for _source, text in found] == ["a", "b", "c"]


async def test_two_lines_that_changed_places_are_of_the_same_day(tmp_path, monkeypatch):
    """Two threads write in another order than they took the time."""
    server, node = tmp_path / "server.log", tmp_path / "node.log"
    ends = "2026-05-06 11:00:09"
    _write(server, _line("11:00:05", "it ended"), ends=ends)
    swapped = _line("11:00:08", "b"), _line("11:00:07", "c")
    _write(node, _line("11:00:06", "the next starts"), *swapped, ends=ends)
    found = await page_reads(monkeypatch, server, node)
    assert [text for _source, text in found] == [
        "it ended",
        "the next starts",
        "b",
        "c",
    ]


async def page_reads(monkeypatch, server, node):
    return await _Page(monkeypatch).reads(("server", server), ("creatures", node))


async def test_a_process_that_starts_later_joins_with_its_file(tmp_path, monkeypatch):
    first, second = tmp_path / "1.log", tmp_path / "2.log"
    _write(first, _line("11:00:00", "the first"))
    files = [("creatures", first), ("creatures", second)]
    # Its file is there with its first line only.
    page = _Page(
        monkeypatch, lambda: None, lambda: _write(second, _line("12:00:00", "x"))
    )
    found = await page.reads(*files)
    assert [text for _source, text in found] == ["the first", "x"]


@pytest.mark.skipif(sys.platform == "win32", reason="an open file cannot be deleted")
async def test_a_file_that_was_deleted_goes_on_as_the_next_one(tmp_path, monkeypatch):
    log = tmp_path / "server.log"
    _write(log, _line("11:00:00", "old"))
    page = _Page(
        monkeypatch,
        lambda: (_write(log, _line("11:00:01", "last"), mode="a"), log.unlink()),
        lambda: None,
        lambda: _write(log, _line("11:00:02", "new")),
        lambda: _write(log, _line("11:00:03", "newer"), mode="a"),
    )
    found = await page.reads(("server", log))
    assert [text for _source, text in found] == ["old", "last", "new", "newer"]


async def test_only_the_end_of_a_long_file_is_read(tmp_path, monkeypatch):
    log = tmp_path / "long.log"
    _write(log, *(_line("11:00:00", f"line {n} {'x' * 100}") for n in range(2000)))
    found = await _Page(monkeypatch).reads(("server", log))
    assert len(found) == 200 and found[-1][1].startswith("line 1999 ")
    # The first of them is a whole line, also when the reading begins inside one.
    monkeypatch.setattr(log_mod, "_FIRST_BYTES", 1000)
    found = await _Page(monkeypatch).reads(("server", log))
    assert 1 < len(found) < 10 and found[0][1].startswith("line ")
