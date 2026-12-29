"""Registered names own independent runtimes, including across reincarnation."""

import asyncio
import json

import pytest

from kohakuterrarium.mcp_server.config import GlobalToolsConfig
from kohakuterrarium.mcp_server.workspaces import WorkspacePool, WorkspaceRegistry
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from tests.helpers.waiting import wait_until


@pytest.fixture
def registry(tmp_path):
    return WorkspaceRegistry(tmp_path / "registry.json")


async def _refused(pool, name="project", reason="stopping"):
    with pytest.raises(ValueError, match=reason):
        async with pool.use(name):
            pytest.fail("the call was admitted")


async def _take_away(pool, operation):
    if operation == "remove":
        await pool.remove("project", force=True)
    else:
        await pool.__aexit__(None, None, None)


@pytest.mark.parametrize(
    "data",
    [
        {"version": 1},
        {"version": 1, "workspaces": None},
        {"version": 1, "workspaces": {}},
        {"version": 2, "workspaces": []},
    ],
    ids=["no list", "null", "an object", "another version"],
)
def test_registry_rejects_malformed_workspace_collection(registry, data):
    registry.path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="Invalid workspace registry"):
        registry.read()


@pytest.mark.parametrize("kind", ["creature", "subagent"])
async def test_unclosed_sessions_keep_workspace_busy(tmp_path, registry, worker, kind):
    registration = registry.add("project", tmp_path)
    config = GlobalToolsConfig(tools=[], delegation=worker(kind))
    model = ScriptedLLM(
        [
            ScriptEntry("answer", match="first"),
            ScriptEntry("slow", match="slow", delay_per_chunk=60),
        ]
    )
    async with WorkspacePool(config, registry, llm_factory=lambda _: model) as pool:
        async with pool.use("project") as runtime:
            submitted = await runtime.delegation.submit("worker", "first")
            assert (await runtime.wait(submitted["job_id"]))["state"] == "done"
        sid = submitted["session_id"]
        with pytest.raises(ValueError, match="busy"):
            await pool.remove("project")
        if kind == "creature":
            slow = await runtime.delegation.submit("worker", "slow", session_id=sid)
            await runtime.cancel(slow["job_id"])
            assert runtime.delegation.sessions()[0]["state"] == "stopped"
            with pytest.raises(ValueError, match="busy"):
                await pool.remove("project")
        assert registry.read()["project"] == registration
        await runtime.delegation.close_session(sid)
        await pool.remove("project")
        assert not registry.read()


@pytest.mark.parametrize("operation", ["remove", "shutdown"])
async def test_failed_cleanup_quarantines_registration(
    tmp_path, registry, held, operation
):
    registry.add("project", tmp_path)
    held.release_startup.touch()
    held.release_cleanup.touch()
    held.fail_cleanup.touch()
    config = GlobalToolsConfig(plugins=[held.entry])
    async with WorkspacePool(config, registry) as pool:
        async with pool.use("project"):
            pass
        with pytest.raises(OSError, match="cleanup"):
            await _take_away(pool, operation)
        assert "project" in registry.read()
        await _refused(pool)
        held.fail_cleanup.unlink()
        await _take_away(pool, operation)
        assert held.unloaded.exists()
        assert bool(registry.read()) == (operation == "shutdown")


@pytest.mark.parametrize("operation", ["shutdown", "remove"])
@pytest.mark.parametrize("cleanup_fails", [False, True], ids=["", "cleanup fails"])
async def test_shutdown_cancels_pending_first_load(
    tmp_path, registry, held, operation, cleanup_fails
):
    registry.add("project", tmp_path)
    if cleanup_fails:
        held.fail_cleanup.touch()

    async def load():
        async with pool.use("project"):
            pytest.fail("admitted after shutdown")

    async with WorkspacePool(GlobalToolsConfig(plugins=[held.entry]), registry) as pool:
        loading = asyncio.create_task(load())
        control = None
        try:
            await wait_until(held.entered.exists, what="workspace load")
            if operation == "remove":
                with pytest.raises(ValueError, match="busy"):
                    await asyncio.wait_for(pool.remove("project"), 30)
            control = asyncio.create_task(_take_away(pool, operation))
            await wait_until(held.cleaning.exists, timeout=20, what="workspace cleanup")
            assert held.cancelled.exists(), "loading never received cancellation"
            assert not control.done()
            assert "project" in registry.read(), "removed before cleanup completed"
            await _refused(pool)
            held.release_cleanup.touch()
            if cleanup_fails:
                with pytest.raises(OSError, match="cleanup failed"):
                    await asyncio.wait_for(control, 60)
                assert "project" in registry.read()
                assert pool.list()[0]["state"] == "draining"
                await _refused(pool)
                held.fail_cleanup.unlink()
                await _take_away(pool, operation)
            else:
                await asyncio.wait_for(control, 60)
                assert loading.cancelled()
            assert loading.done(), "an admitted request still waits for the load"
            assert held.unloaded.exists()
            assert bool(registry.read()) == (operation == "shutdown")
        finally:
            held.release_startup.touch()
            held.release_cleanup.touch()
            held.fail_cleanup.unlink(missing_ok=True)
            loading.cancel()
            await asyncio.gather(
                *(task for task in (loading, control) if task), return_exceptions=True
            )


async def test_a_call_that_arrives_after_its_client_was_removed_starts_nothing(
    tmp_path, registry
):
    """It was let in just before; nobody would ever end what it starts."""
    registry.add("project", tmp_path)
    async with WorkspacePool(GlobalToolsConfig(), registry) as pool:

        async def writes(caller):
            async with pool.use("project", caller) as runtime:
                args = {"path": f"{caller}.txt", "content": "here"}
                return await runtime.call("write", args, caller=caller)

        calls = [asyncio.create_task(writes(who)) for who in ("goes", "stays")]
        await pool.end_caller("goes")
        with pytest.raises(ValueError, match="removed"):
            await calls[0]
        assert (await calls[1]).success
        assert not (tmp_path / "goes.txt").exists()


async def test_clients_wait_for_nobody_else_and_write_over_nobody(tmp_path, registry):
    registry.add("project", tmp_path)
    (tmp_path / "note.txt").write_text("before")
    note = {"path": "note.txt"}
    waits = {"command": "while [ ! -f go ]; do sleep 0.05; done"}
    async with WorkspacePool(GlobalToolsConfig(), registry) as pool:
        async with pool.use("project") as runtime:
            await runtime.call("read", note, caller="one")
            busy = asyncio.create_task(runtime.call("bash", waits, caller="one"))
            await runtime.call("read", note, caller="two")
            by_two = {**note, "content": "by two"}
            changed = await runtime.call("write", by_two, caller="two")
            assert changed.success and not busy.done()
            (tmp_path / "go").touch()
            await busy
            by_one = {**note, "content": "by one"}
            late = await runtime.call("write", by_one, caller="one")
            assert "modified since last read" in late.error
    assert (tmp_path / "note.txt").read_text() == "by two"


async def test_missing_directory_is_local_failure_and_registration_is_dynamic(
    tmp_path, registry
):
    missing = tmp_path / "missing"
    missing.mkdir()
    registry.add("missing", missing)
    missing.rmdir()
    async with WorkspacePool(GlobalToolsConfig(), registry) as pool:
        await _refused(pool, "missing", "directory")
        await _refused(pool, "never registered", "Unknown workspace")
        registry.add("working", tmp_path)
        async with pool.use("working"):
            pass
        states = {w["workspace_id"]: w["state"] for w in pool.list()}
        assert states == {"missing": "unavailable", "working": "ready"}
