"""Who may hold a session file: any number of users, or one fast read alone."""

import asyncio
import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

import kohakuterrarium.session.occupancy.gate as gate_module
from kohakuterrarium.session.occupancy.gate import (
    REASON_FAST_ACTIVE,
    REASON_LEGACY_ENROLLED,
    REASON_LEGACY_PENDING,
    REASON_LEGACY_RELEASE_UNCERTAIN,
    REASON_NOT_ELIGIBLE,
    REASON_OK,
    OccupancySnapshot,
    ResourceGate,
    ResourceReleaseError,
)
from tests.helpers.waiting import wait_until

FREE = OccupancySnapshot()


class Clock:
    """The time of the gate; every waiting user looks again at once."""

    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        self.now += 1.0
        return self.now


@pytest.fixture
def gate():
    return ResourceGate(wait_log_interval=0.01)


@pytest.fixture
def path(tmp_path):
    return tmp_path / "s.kohakutr"


@pytest.fixture
def workers():
    with ThreadPoolExecutor(4) as pool:
        yield pool


async def pending(gate, path, count=1):
    await wait_until(
        lambda: gate.snapshot(path).legacy_pending == count, what="a waiting user"
    )


def refusal(gate, path):
    admission = gate.try_fast(path, eligible=True)
    assert admission.lease is None
    return admission.reason


def admitted(gate, path):
    admission = gate.try_fast(path, eligible=True)
    assert admission.reason == REASON_OK
    return admission.lease


def test_a_read_that_did_not_ask_to_be_fast_is_refused(gate, path):
    assert gate.try_fast(path).reason == REASON_NOT_ELIGIBLE
    assert gate.snapshot(path) == FREE


def test_users_share_a_file_and_keep_fast_reads_out(gate, path):
    first = gate.acquire_legacy(path, "open")
    second = gate.acquire_legacy(path, "fork")
    for lease, left in ((first, 1), (second, 0)):
        assert refusal(gate, path) == REASON_LEGACY_ENROLLED
        lease.finish(source_released=True)
        assert gate.snapshot(path).legacy_active == left
    assert gate.snapshot(path) == FREE


def test_one_fast_read_at_a_time(gate, path):
    first = admitted(gate, path)
    assert refusal(gate, path) == REASON_FAST_ACTIVE
    first.finish(source_released=True)
    admitted(gate, path).finish(source_released=True)
    assert gate.snapshot(path) == FREE


def test_every_spelling_of_a_path_is_one_file(gate, path, monkeypatch):
    path.write_bytes(b"")
    monkeypatch.chdir(path.parent)
    spellings = ["s.kohakutr", path.as_uri(), str(path).replace("\\", "/")]
    if os.name == "nt":
        spellings.append(str(path).swapcase())
    lease = gate.acquire_legacy(path, "open")
    assert [refusal(gate, name) for name in spellings] == (
        [REASON_LEGACY_ENROLLED] * len(spellings)
    )
    lease.finish(source_released=True)


async def test_a_waiting_user_comes_before_the_next_fast_read(gate, path, workers):
    fast = admitted(gate, path)
    user = workers.submit(gate.acquire_legacy, path, "open")
    try:
        await pending(gate, path)
        assert refusal(gate, path) == REASON_LEGACY_PENDING
        assert not user.done()
    finally:
        fast.finish(source_released=True)
    lease = user.result(timeout=30)
    assert refusal(gate, path) == REASON_LEGACY_ENROLLED
    lease.finish(source_released=True)
    assert gate.snapshot(path) == FREE


@pytest.mark.parametrize("while_it", ["waits", "logs"])
async def test_who_waits_for_one_file_blocks_no_other(
    path, tmp_path, workers, monkeypatch, while_it
):
    gate = ResourceGate(wait_log_interval=0.01 if while_it == "logs" else 60)
    logging_now, go_on = threading.Event(), threading.Event()

    def slow_log(*_, **__):
        logging_now.set()
        go_on.wait(30)

    if while_it == "logs":
        monkeypatch.setattr(gate_module.logger, "debug", slow_log)
    fast = admitted(gate, path)
    user = workers.submit(gate.acquire_legacy, path, "open")
    try:
        await pending(gate, path)
        if while_it == "logs":
            assert await asyncio.to_thread(logging_now.wait, 5)
        other = workers.submit(gate.acquire_legacy, tmp_path / "other", "open")
        other.result(timeout=30).finish(source_released=True)
        assert not user.done()
    finally:
        go_on.set()
        fast.finish(source_released=True)
    user.result(timeout=30).finish(source_released=True)


async def test_a_long_wait_is_logged_with_its_time(path, workers, monkeypatch, caplog):
    monkeypatch.setattr(gate_module, "time", Clock())
    gate = ResourceGate(wait_log_interval=0.01)
    caplog.set_level(logging.DEBUG, gate_module.logger.name)
    fast = admitted(gate, path)
    user = workers.submit(gate.acquire_legacy, path, "open")
    try:
        await wait_until(lambda: caplog.records, what="a log line")
    finally:
        fast.finish(source_released=True)
    user.result(timeout=30).finish(source_released=True)
    assert caplog.records[0].operation == "open"
    assert caplog.records[0].elapsed > 0


def test_a_lease_counts_once(gate, path):
    first = gate.acquire_legacy(path, "open")
    first.finish(source_released=True)
    second = gate.acquire_legacy(path, "open")
    for released in (True, False):
        first.finish(source_released=released)
    assert gate.snapshot(path) == OccupancySnapshot(legacy_active=1, registered=True)
    second.finish(source_released=True)
    assert gate.snapshot(path) == FREE


def test_a_handle_that_may_be_open_keeps_fast_reads_out_for_good(gate, path):
    lease = gate.acquire_legacy(path, "open")
    lease.finish(source_released=False)
    assert refusal(gate, path) == REASON_LEGACY_RELEASE_UNCERTAIN
    gate.acquire_legacy(path, "open").finish(source_released=True)
    lease.finish(source_released=True)
    assert refusal(gate, path) == REASON_LEGACY_RELEASE_UNCERTAIN


def test_a_fast_read_that_may_be_open_keeps_everybody_out(gate, path):
    lease = admitted(gate, path)
    lease.finish(source_released=False)
    lease.finish(source_released=True)
    with pytest.raises(ResourceReleaseError):
        gate.acquire_legacy(path, "open")
    with pytest.raises(ResourceReleaseError):
        gate.try_fast(path, eligible=True)


async def test_who_waits_for_such_a_fast_read_is_told(gate, path, workers):
    fast = admitted(gate, path)
    user = workers.submit(gate.acquire_legacy, path, "open")
    try:
        await pending(gate, path)
    finally:
        fast.finish(source_released=False)
    with pytest.raises(ResourceReleaseError):
        user.result(timeout=30)
    assert gate.snapshot(path) == OccupancySnapshot(new_uncertain=True, registered=True)


def test_a_lease_that_was_lost_still_counts(gate, path):
    gate.try_fast(path, eligible=True)
    assert refusal(gate, path) == REASON_FAST_ACTIVE


async def test_a_cancelled_request_keeps_the_file_until_its_thread_ends(gate, path):
    entered, go_on = threading.Event(), threading.Event()

    def use():
        lease = gate.acquire_legacy(path, "open")
        entered.set()
        go_on.wait(30)
        lease.finish(source_released=True)

    task = asyncio.create_task(asyncio.to_thread(use))
    try:
        assert await asyncio.to_thread(entered.wait, 5)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        assert gate.snapshot(path).legacy_active == 1
    finally:
        go_on.set()
    await wait_until(lambda: gate.snapshot(path) == FREE, what="the end of the thread")
