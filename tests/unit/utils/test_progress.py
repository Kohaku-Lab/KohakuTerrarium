"""Progress reports reach the listener of the operation that makes them."""

import asyncio

import pytest

from kohakuterrarium.utils.progress import progress_sink, report_progress


def test_a_report_without_a_listener_is_dropped():
    report_progress("anything", 1, 2)


def test_reports_reach_only_the_listener_in_scope():
    seen = []
    with progress_sink(lambda *report: seen.append(report)):
        report_progress("copying")
        report_progress("migrating", 4, 10)
    report_progress("after")
    assert seen == [("copying", None, None), ("migrating", 4, 10)]


def test_a_failing_listener_does_not_fail_the_work():
    def broken(*report):
        raise RuntimeError("listener bug")

    with progress_sink(broken):
        report_progress("migrating", 1, 2)


@pytest.mark.asyncio
async def test_tasks_and_threads_report_to_the_listener_that_started_them():
    first, second = [], []

    async def work(label):
        await asyncio.to_thread(report_progress, label, 1, 1)
        report_progress(f"{label}-done")

    with progress_sink(lambda *report: first.append(report[0])):
        one = asyncio.create_task(work("a"))
    with progress_sink(lambda *report: second.append(report[0])):
        two = asyncio.create_task(work("b"))
    await asyncio.gather(one, two)
    assert first == ["a", "a-done"]
    assert second == ["b", "b-done"]
