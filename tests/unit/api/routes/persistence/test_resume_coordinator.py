"""Unit tests for the per-session resume coordinator."""

import asyncio

import pytest

from kohakuterrarium.api.routes.persistence.resume.coordinator import (
    ResumeCoordinator,
    session_coordination_key,
)
from kohakuterrarium.api.routes.persistence.resume.resume import (
    ClusterMember,
    ResumeRequest,
)
from kohakuterrarium.api.routes.persistence.resume.request import resume_intent
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.utils.progress import report_progress


@pytest.mark.asyncio
async def test_same_session_shares_one_in_flight_resume():
    coordinator = ResumeCoordinator()
    started = asyncio.Event()
    release = asyncio.Event()
    calls = 0

    async def resume():
        nonlocal calls
        calls += 1
        started.set()
        await release.wait()
        return object()

    first = asyncio.create_task(coordinator.run("session-a", resume))
    await started.wait()
    second = asyncio.create_task(coordinator.run("session-a", resume))
    await asyncio.sleep(0)

    assert calls == 1
    release.set()
    first_result, second_result = await asyncio.gather(first, second)
    assert first_result is second_result


@pytest.mark.asyncio
async def test_different_sessions_resume_independently():
    coordinator = ResumeCoordinator()
    started: list[str] = []
    both_started = asyncio.Event()
    release = asyncio.Event()

    async def resume(key: str):
        started.append(key)
        if len(started) == 2:
            both_started.set()
        await release.wait()
        return key

    first = asyncio.create_task(coordinator.run("session-a", lambda: resume("a")))
    second = asyncio.create_task(coordinator.run("session-b", lambda: resume("b")))
    await asyncio.wait_for(both_started.wait(), timeout=1)

    release.set()
    assert await asyncio.gather(first, second) == ["a", "b"]


@pytest.mark.asyncio
async def test_cancelling_waiter_does_not_cancel_shared_resume():
    coordinator = ResumeCoordinator()
    started = asyncio.Event()
    release = asyncio.Event()

    async def resume():
        started.set()
        await release.wait()
        return "resumed"

    cancelled_waiter = asyncio.create_task(coordinator.run("session-a", resume))
    await started.wait()
    remaining_waiter = asyncio.create_task(coordinator.run("session-a", resume))
    await asyncio.sleep(0)

    cancelled_waiter.cancel()
    with pytest.raises(asyncio.CancelledError):
        await cancelled_waiter

    release.set()
    assert await remaining_waiter == "resumed"


@pytest.mark.asyncio
async def test_conflicting_intent_is_rejected_without_second_operation():
    coordinator = ResumeCoordinator()
    started = asyncio.Event()
    release = asyncio.Event()
    calls = 0

    async def resume():
        nonlocal calls
        calls += 1
        started.set()
        await release.wait()
        return "resumed"

    first = asyncio.create_task(coordinator.run("session-a", resume, intent="worker-a"))
    await started.wait()
    with pytest.raises(RuntimeError, match="conflicting resume request"):
        await coordinator.run("session-a", resume, intent="worker-b")
    release.set()

    assert await first == "resumed"
    assert calls == 1


@pytest.mark.asyncio
async def test_nested_override_order_shares_but_changed_override_conflicts():
    coordinator = ResumeCoordinator()
    started = asyncio.Event()
    release = asyncio.Event()
    calls = 0

    async def resume():
        nonlocal calls
        calls += 1
        started.set()
        await release.wait()
        return object()

    first_body = ResumeRequest(
        on_node="w1",
        members=[
            ClusterMember(sid="sid-a", on_node="w1"),
            ClusterMember(sid="sid-b", on_node="w2"),
        ],
        member_workspace_overrides={
            "sid-a": {"alice": "/work/a", "shared": "/work/shared"},
            "sid-b": {"bob": "/work/b"},
        },
        member_pwd_overrides={"sid-b": "/fallback/b"},
    )
    reordered_body = ResumeRequest(
        on_node="w1",
        members=[
            ClusterMember(sid="sid-b", on_node="w2"),
            ClusterMember(sid="sid-a", on_node="w1"),
        ],
        member_workspace_overrides={
            "sid-b": {"bob": "/work/b"},
            "sid-a": {"shared": "/work/shared", "alice": "/work/a"},
        },
        member_pwd_overrides={"sid-b": "/fallback/b"},
    )
    changed_body = reordered_body.model_copy(deep=True)
    changed_body.member_workspace_overrides["sid-a"]["alice"] = "/work/other"

    first_intent = resume_intent(first_body)
    assert resume_intent(reordered_body) == first_intent
    assert resume_intent(changed_body) != first_intent

    first = asyncio.create_task(
        coordinator.run("session-a", resume, intent=first_intent)
    )
    await started.wait()
    same = asyncio.create_task(
        coordinator.run(
            "session-a",
            resume,
            intent=resume_intent(reordered_body),
        )
    )
    await asyncio.sleep(0)
    with pytest.raises(RuntimeError, match="conflicting resume request"):
        await coordinator.run(
            "session-a",
            resume,
            intent=resume_intent(changed_body),
        )

    release.set()
    first_result, same_result = await asyncio.gather(first, same)
    assert first_result is same_result
    assert calls == 1


@pytest.mark.asyncio
async def test_failure_is_removed_and_next_call_retries():
    coordinator = ResumeCoordinator()
    attempts = 0

    async def resume():
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise RuntimeError("resume failed")
        return "resumed"

    with pytest.raises(RuntimeError, match="resume failed"):
        await coordinator.run("session-a", resume)

    assert await coordinator.run("session-a", resume) == "resumed"
    assert attempts == 2


def test_saved_cluster_members_with_one_identity_share_coordination_key(tmp_path):
    first_path = tmp_path / "first.kohakutr"
    second_path = tmp_path / "second.kohakutr"
    first = SessionStore(first_path)
    first.init_meta("first", "agent", "/cfg", str(tmp_path), ["first"])
    conversation_id = first.meta["conversation_id"]
    first.close(update_status=False)
    second = SessionStore(second_path)
    second.init_meta("second", "agent", "/cfg", str(tmp_path), ["second"])
    second.meta["conversation_id"] = conversation_id
    second.close(update_status=False)

    assert session_coordination_key(first_path, tmp_path) == session_coordination_key(
        second_path, tmp_path
    )


def test_missing_path_key_has_no_filesystem_side_effect(tmp_path):
    missing = tmp_path / "missing.kohakutr"

    key = session_coordination_key(missing, tmp_path)

    assert ":path:" in key
    assert missing.exists() is False


def test_merged_source_and_target_share_coordination_key(tmp_path):
    source = SessionStore(tmp_path / "old.kohakutr")
    target = SessionStore(tmp_path / "current.kohakutr")
    try:
        source.init_meta("old", "agent", "/cfg", str(tmp_path), ["alice"])
        target.init_meta("current", "agent", "/cfg", str(tmp_path), ["alice"])
        source.meta["resume_successor"] = {
            "state": "ready",
            "kind": "merge",
            "agents": ["alice"],
            "targets": [
                {"path": target.path, "conversation_id": target.meta["conversation_id"]}
            ],
        }
        source.checkpoint()
        target.checkpoint()
        assert session_coordination_key(
            source.path, tmp_path
        ) == session_coordination_key(target.path, tmp_path)
    finally:
        source.close(update_status=False)
        target.close(update_status=False)


@pytest.mark.asyncio
async def test_started_operation_reports_progress_and_stays_readable_when_done():
    coordinator = ResumeCoordinator()
    release = asyncio.Event()

    async def resume():
        report_progress("migrating", 2, 5)
        await release.wait()
        return "session"

    flight = coordinator.start("session-a", resume, intent="x")
    await asyncio.sleep(0)
    assert coordinator.start("session-a", resume, intent="x") is flight
    assert flight.status() == {
        "status": "running",
        "operation": flight.operation,
        "phase": "migrating",
        "done": 2,
        "total": 5,
    }
    with pytest.raises(RuntimeError, match="conflicting resume request"):
        coordinator.start("session-a", resume, intent="other")

    release.set()
    assert await flight.task == "session"
    await asyncio.sleep(0)
    assert coordinator.find(flight.operation) is flight
    # The session is free again: the next request is a new operation.
    release.clear()
    later = coordinator.start("session-a", resume, intent="other")
    assert later is not flight
    release.set()
    await later.task


@pytest.mark.asyncio
async def test_finished_operation_is_forgotten_after_the_retention_window():
    coordinator = ResumeCoordinator()

    async def fail():
        raise ValueError("no such workspace")

    flight = coordinator.start("session-a", fail)
    with pytest.raises(ValueError):
        await flight.task
    await asyncio.sleep(0)
    kept = coordinator.find(flight.operation)
    assert kept is flight and isinstance(kept.task.exception(), ValueError)
    # A window already over, whatever the clock's resolution.
    coordinator.RETAIN_SECONDS = -1.0
    assert coordinator.find(flight.operation) is None
