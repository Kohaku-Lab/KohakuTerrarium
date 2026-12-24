"""Unit tests for ``laboratory/node/apart/process.py``, with real processes."""

import asyncio
import os
import signal
import sys

import psutil
import pytest

from kohakuterrarium.laboratory.node.apart.order import NodeOrder
from kohakuterrarium.laboratory.node.apart.process import NodeProcess, start_early
from kohakuterrarium.utils.desktop_launch import LAUNCH_ENV
from tests.helpers.waiting import wait_until

pytestmark = [pytest.mark.asyncio, pytest.mark.timeout(60)]


def _started(action) -> psutil.Process:
    """The process that ``action`` started."""
    me = psutil.Process()
    before = set(me.children())
    action()
    (new,) = set(me.children()) - before
    return new


async def test_the_process_that_started_early_is_used_unless_its_surroundings_changed(
    monkeypatch, tmp_path
):
    monkeypatch.setenv("KT_NODE_PROCESS", "separate")
    monkeypatch.setenv(LAUNCH_ENV, "the key to the window")
    early = _started(start_early)
    assert LAUNCH_ENV not in early.environ()
    # The server takes the key out before it needs the process.
    monkeypatch.delenv(LAUNCH_ENV)
    used = NodeProcess(NodeOrder(str(tmp_path)))
    assert used.pid == early.pid
    # No host answers it: it still hears that it is to end, and is not killed.
    assert await used.stop(20) == 0

    early = _started(start_early)
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "another"))
    other = NodeProcess(NodeOrder(str(tmp_path)))
    try:
        assert other.pid != early.pid
        # The system may show the environment of the program that started it at first.
        lives_in = psutil.Process(other.pid).environ
        folder = os.environ["KT_CONFIG_DIR"]
        await wait_until(lambda: lives_in().get("KT_CONFIG_DIR") == folder)
        # Nobody needs the first one any more, and it knows.
        assert early.wait(20) in (0, None)
    finally:
        await other.stop(20)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")
async def test_a_signal_to_every_process_leaves_the_end_to_the_host(tmp_path):
    node = NodeProcess(NodeOrder(str(tmp_path)))
    log = node.log_path
    await wait_until(
        lambda: log.exists() and "node process starts" in log.read_text("utf-8"),
        timeout=40,
    )
    for name in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
        os.kill(node.pid, name)
    with pytest.raises(asyncio.TimeoutError):
        await asyncio.wait_for(asyncio.shield(node.ended), 1)
    assert await node.stop(20) == 0


async def test_nothing_starts_early_where_creatures_run_in_the_server(monkeypatch):
    monkeypatch.setenv("KT_NODE_PROCESS", "same")
    before = psutil.Process().children()
    start_early()
    assert psutil.Process().children() == before
