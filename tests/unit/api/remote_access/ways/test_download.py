import asyncio
import threading

import pytest

from kohakuterrarium.api.remote_access.ways.download import ProgramDownload
from kohakuterrarium.serving.tunnel.cloudflared.program import ProgramError


class _Program:
    """A program whose download goes on when the test says so."""

    available = True
    size = 1000

    def __init__(self):
        self.present = False
        self.go = threading.Event()
        self.failure = None
        self.downloads = 0

    def download(self, progress):
        self.downloads += 1
        for done in range(1, 501):
            progress(done, 1000)
        self.go.wait(20)
        if self.failure:
            raise self.failure
        self.present = True


async def _until(happens):
    async with asyncio.timeout(20):
        while not happens():
            await asyncio.sleep(0.01)


async def test_it_runs_once_and_shows_its_steps():
    program = _Program()
    download = ProgramDownload(program)
    changes = []
    download.on_change = lambda: changes.append(download.status())
    assert download.status()["done"] is None and program.downloads == 0
    download.start()
    download.start()
    await _until(lambda: download.status()["done"] == 500)
    # Many small pieces, few changes for a page to follow.
    assert 5 < len(changes) < 40
    program.go.set()
    await _until(lambda: changes[-1] is None)
    assert program.downloads == 1
    download.start()
    assert program.downloads == 1


@pytest.mark.parametrize(
    "failure, reason",
    [
        (ProgramError("fingerprint_wrong"), "fingerprint_wrong"),
        (RuntimeError("unexpected"), "download_failed"),
    ],
)
async def test_a_failure_is_shown_and_can_be_tried_again(failure, reason):
    program = _Program()
    program.failure = failure
    program.go.set()
    download = ProgramDownload(program)
    download.start()
    await _until(lambda: download.status()["reason"])
    assert download.status()["reason"] == reason
    assert download.status()["done"] is None
    program.failure = None
    download.start()
    await _until(lambda: download.status() is None)


async def test_nothing_is_offered_where_there_is_no_program():
    program = _Program()
    program.available = False
    download = ProgramDownload(program)
    download.start()
    assert download.status() is None and program.downloads == 0
