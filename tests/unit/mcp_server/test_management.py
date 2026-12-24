"""Local registration commands: one slot, never executed twice, never lost silently."""

import asyncio
import os
from contextlib import asynccontextmanager

import pytest

from kohakuterrarium.mcp_server.config import GlobalToolsConfig
from kohakuterrarium.mcp_server.management import (
    manage,
    management_snapshot,
    serve_management,
)
from kohakuterrarium.mcp_server.records import read_json, write_json
from kohakuterrarium.mcp_server.service import is_running
from kohakuterrarium.mcp_server.workspaces import WorkspacePool
from tests.helpers.waiting import wait_until

READY = {"protocol_version": 1, "state": "ready"}


def _ask(store, request_id, *, run_id="run", operation="add", name="project", **more):
    """Put a command into the slot, as another process does."""
    write_json(
        store.control_path,
        {
            "run_id": run_id,
            "request_id": request_id,
            "operation": operation,
            "name": name,
            "path": str(store.home_dir),
            **more,
        },
    )


async def _answer(store, request_id, run_id="run"):
    def acknowledged():
        if not store.response_path.is_file():
            return None
        data = read_json(store.response_path)
        same = (data.get("run_id"), data.get("request_id")) == (run_id, request_id)
        return data if same else None

    return await wait_until(acknowledged, what="management acknowledgement")


@asynccontextmanager
async def _serving(store, run_id="run"):
    """The consumer of one run after its first look at the slot, and its health."""
    health = {}
    async with WorkspacePool(GlobalToolsConfig(), store.registry) as pool:
        task = asyncio.create_task(serve_management(store, run_id, pool, health=health))
        await asyncio.sleep(0)
        try:
            yield task, health
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


def test_offline_registry_lifecycle_does_not_create_or_start_endpoint(tmp_path, store):
    first = manage(store, "add", name="a", path=tmp_path)
    manage(store, "add", name="b", path=tmp_path)
    assert not store.record_path.exists() and not is_running(store)
    with pytest.raises(ValueError, match="already"):
        manage(store, "add", name="a", path=tmp_path)
    listed = manage(store, "list")
    assert {w["workspace_id"] for w in listed["workspaces"]} == {"a", "b"}
    assert listed["management"] == {"state": "stopped"}
    assert manage(store, "remove", name="a")["removed"]
    second = manage(store, "add", name="a", path=tmp_path)
    assert first["registration_id"] != second["registration_id"]


@pytest.mark.parametrize("payload", ["{broken", "[]", "null"])
async def test_damaged_request_does_not_kill_consumer(store, payload):
    store.directory.mkdir(parents=True)
    store.control_path.write_text(payload)
    async with _serving(store) as (task, health):
        assert not task.done() and health["state"] == "degraded"
        _ask(store, "fixed")
        reply = await _answer(store, "fixed")
        saved = store.registry.read()["project"]
        assert reply["result"]["registration_id"] == saved.registration_id


async def test_response_write_retry_does_not_execute_twice(store, monkeypatch):
    _ask(store, "add-once")
    replace = os.replace
    blocked = True

    def fail_response(source, destination):
        if blocked and destination == store.response_path:
            raise OSError("Response disk unavailable")
        return replace(source, destination)

    monkeypatch.setattr(os, "replace", fail_response)
    async with _serving(store) as (task, health):
        await wait_until(lambda: health["state"] == "degraded", what="failed reply")
        registration = store.registry.read()["project"]
        assert not task.done()
        blocked = False
        reply = await _answer(store, "add-once")
        assert reply["result"]["registration_id"] == registration.registration_id
        assert store.registry.read()["project"] == registration


@pytest.mark.parametrize(
    "change",
    [{"force": "yes"}, {"operation": "oops"}, {"name": None}, {"unexpected": True}],
    ids=lambda change: next(iter(change)),
)
async def test_invalid_command_is_acknowledged_without_mutation(store, change):
    entry = store.registry.add("project", store.home_dir)
    _ask(store, "invalid", **{"operation": "remove", **change})
    async with _serving(store):
        reply = await _answer(store, "invalid")
        assert "not executed" in reply["error"]
        assert store.registry.read()["project"] == entry


@pytest.mark.parametrize(
    "payload",
    ["{broken", "[]", '{"run_id":"run","request_id":"pending","result":"broken"}'],
)
async def test_invalid_acknowledgement_never_authorizes_execution(store, payload):
    _ask(store, "pending")
    store.response_path.write_text(payload)
    async with _serving(store) as (task, health):
        assert not store.registry.read()
        assert not task.done() and health["state"] == "degraded"


async def test_restart_ignores_old_request_and_response(store):
    _ask(store, "old-request", run_id="old", name="old")
    async with _serving(store, "new"):
        write_json(
            store.response_path,
            {"run_id": "old", "request_id": "reused", "result": {"workspaces": []}},
        )
        _ask(store, "reused", run_id="new", name="new")
        reply = await _answer(store, "reused", "new")
        assert reply["result"]["workspace_id"] == "new"
        assert set(store.registry.read()) == {"new"}


async def test_a_command_that_comes_after_stop_is_not_executed(store):
    write_json(store.stop_path, {"run_id": "run"})
    _ask(store, "late")
    async with _serving(store) as (task, health):
        await asyncio.wait_for(task, 5)
        assert health["state"] == "stopping" and not store.registry.read()


@pytest.mark.parametrize(
    "runtime, records, reason",
    [
        ({}, {}, "ownership"),
        ({"run_id": "run"}, {}, "restart"),
        (
            {"run_id": "run", "management": {**READY, "state": "failed"}},
            {},
            "restart",
        ),
        (
            {"run_id": "run", "management": {**READY, "state": "stopping"}},
            {},
            "stopping",
        ),
        (
            {"run_id": "run", "management": READY},
            {"stop": {"run_id": "run"}},
            "stopping",
        ),
        (
            {"run_id": "run", "management": READY},
            {
                "control": {"run_id": "run", "request_id": "x", "operation": "list"},
                "response": {"run_id": "old", "request_id": "x", "result": {}},
            },
            "pending",
        ),
    ],
    ids=[
        "no run known",
        "older server",
        "consumer failed",
        "server stopping",
        "stop asked for",
        "only another run answered",
    ],
)
def test_no_command_goes_to_a_server_that_may_not_answer(
    tmp_path, store, runtime, records, reason
):
    write_json(store.runtime_path, runtime)
    for name, data in records.items():
        write_json(getattr(store, f"{name}_path"), data)
    slot = store.control_path
    before = slot.read_bytes() if slot.exists() else None
    with store.instance_lock:
        with pytest.raises(RuntimeError, match=reason):
            manage(store, "add", name="project", path=tmp_path, wait=0.01)
    assert (slot.read_bytes() if slot.exists() else None) == before
    assert not store.registry.read()


def test_unconfirmed_command_allows_read_only_snapshot(tmp_path, store):
    store.registry.add("existing", tmp_path)
    write_json(store.runtime_path, {"run_id": "run", "management": READY})
    with store.instance_lock:
        with pytest.raises(RuntimeError, match="unconfirmed"):
            manage(store, "add", name="project", path=tmp_path, wait=0.01)
        before = store.control_path.read_bytes()
        listed = manage(store, "list", wait=0.01)
        assert listed["source"] == "registry_snapshot"
        assert listed["management"]["outcome"] == "unconfirmed"
        (existing,) = listed["workspaces"]
        assert (existing["workspace_id"], existing["state"]) == ("existing", "unknown")
        with pytest.raises(RuntimeError, match="pending"):
            manage(store, "add", name="other", path=tmp_path, wait=0.01)
        assert store.control_path.read_bytes() == before


def test_list_does_not_wait_on_mutating_cli_lock(tmp_path, store):
    store.registry.add("project", tmp_path)
    with store.command_lock:
        listed = manage(store, "list")
    assert listed["source"] == "registry_snapshot"
    assert listed["workspaces"][0]["state"] == "unknown"
    assert not store.control_path.exists()


async def test_unexpected_consumer_exit_is_reported_as_failed(store):
    async with _serving(store) as (task, health):
        assert management_snapshot(task, health)["state"] == "ready"
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        assert management_snapshot(task, health)["state"] == "failed"


async def test_concurrent_callers_share_one_command_slot_without_overwrite(
    tmp_path, store
):
    write_json(store.runtime_path, {"run_id": "run", "management": READY})

    def add(name):
        return asyncio.create_task(
            asyncio.to_thread(manage, store, "add", name=name, path=tmp_path)
        )

    with store.instance_lock:
        first = add("first")
        await wait_until(store.control_path.exists, what="control record")
        second = add("second")
        await asyncio.sleep(0.05)
        async with _serving(store):
            results = await asyncio.gather(first, second)
    assert [r["workspace_id"] for r in results] == ["first", "second"]
    assert set(store.registry.read()) == {"first", "second"}
