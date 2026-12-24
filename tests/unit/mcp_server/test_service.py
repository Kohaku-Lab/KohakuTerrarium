"""Lifecycle refuses configuration mutation while an instance owns its lock."""

import subprocess
import sys
import threading
import time

import pytest

from kohakuterrarium.mcp_server import service
from kohakuterrarium.mcp_server.endpoint import EndpointStore
from kohakuterrarium.mcp_server.records import write_json
from kohakuterrarium.mcp_server.service import connection, start, status, stop
from kohakuterrarium.mcp_server.setup import SetupSession
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy


def test_existing_instance_and_stale_records(tmp_path):
    store = EndpointStore(tmp_path / "home")
    record = store.configure(public_origin="https://example.com")
    write_json(
        store.runtime_path,
        {
            "run_id": "old",
            "state": "ready",
            "public_ready": True,
            "tunnel_state": "online",
        },
    )
    assert status(store)["state"] == "stopped"
    assert status(store)["tunnel_state"] == "stopped"
    with store.instance_lock:
        assert start(store)["run_id"] == "old"
        with pytest.raises(TypeError):
            start(store, port=9999)
        assert store.load().port == record.port
    assert stop(store)["state"] == "stopped"
    assert store.load().secret == record.secret


def test_restart_prevalidates_and_serializes_stop_and_start(tmp_path, monkeypatch):
    store = EndpointStore(tmp_path / "home")
    store.configure(public_origin="https://example.com", tunnel="external")
    calls = []

    def stopped(store, *, wait, locked):
        assert locked
        with pytest.raises(FileLockBusy):
            FileLock(store.command_lock.path).acquire()
        calls.append("stop")

    def started(store, *, wait, planned):
        assert planned[0].public_origin == "https://example.com" and wait == 40
        calls.append("start")
        return {"state": "ready"}

    monkeypatch.setattr(service, "_stop", stopped)
    monkeypatch.setattr(service, "_start", started)
    assert service.restart(store, wait=40)["state"] == "ready"
    assert calls == ["stop", "start"]
    calls.clear()
    with pytest.raises(ValueError):
        service.restart(store, wait=0)
    assert not calls
    monkeypatch.setattr(
        store, "validate", lambda record: (_ for _ in ()).throw(ValueError("invalid"))
    )
    with pytest.raises(ValueError, match="invalid"):
        service.restart(store)
    assert not calls


def test_restart_does_not_start_after_failed_stop(tmp_path, monkeypatch):
    store = EndpointStore(tmp_path / "home")
    store.configure(public_origin="https://example.com", tunnel="external")
    monkeypatch.setattr(
        service,
        "_stop",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("stop failed")),
    )
    monkeypatch.setattr(
        service,
        "_start",
        lambda *args, **kwargs: pytest.fail("started after failed stop"),
    )
    with pytest.raises(RuntimeError, match="stop failed"):
        service.restart(store)


def test_corrupt_runtime_with_live_lock_reports_unknown_health(tmp_path):
    store = EndpointStore(tmp_path / "home")
    store.configure(public_origin="https://example.com", tunnel="external")
    store.runtime_path.write_text("{broken")
    with store.instance_lock:
        snapshot = status(store)
        assert snapshot["state"] == "unresponsive"
        assert snapshot["running"] and not snapshot["public_ready"]
        with pytest.raises(RuntimeError, match="no process was signalled"):
            stop(store)


def test_running_snapshot_survives_reconfiguration(tmp_path):
    store = EndpointStore(tmp_path / "home")
    original = store.configure(public_origin="https://old.example", tunnel="external")
    run_id = "a" * 32
    store.save_active(run_id, original)
    write_json(
        store.runtime_path, {"run_id": run_id, "state": "ready", "public_ready": True}
    )
    with store.instance_lock:
        session = SetupSession.open(store)
        session.save(session.prepare(public_origin="https://new.example", port=9000))
        snapshot = start(store)
        assert snapshot["public_origin"] == original.public_origin
        assert snapshot["port"] == original.port
        assert snapshot["restart_required"]
        assert set(snapshot["pending_changes"]) == {"public_origin", "port"}
        assert snapshot["configured"]["public_origin"] == "https://new.example"
        assert original.secret not in str(snapshot)
        assert connection(store).url == original.url
        assert connection(store, configured=True).url == store.load().url
        assert store.load_active(run_id) == original
        with pytest.raises(ValueError, match="Active configuration"):
            store.load_active("b" * 32)
    assert connection(store).url == store.load().url


def test_a_temporary_run_is_refused_beside_a_running_setup(tmp_path):
    store = EndpointStore(tmp_path / "home")
    record = store.configure(public_origin="https://example.com", tunnel="external")
    store.save_active("run", record)
    write_json(store.runtime_path, {"run_id": "run", "state": "ready"})
    with store.instance_lock:
        with pytest.raises(RuntimeError, match="stop"):
            start(store, temporary=True)
        assert start(store)["public_origin"] == "https://example.com"


def test_rotate_preserves_configuration_and_invalidates_stale_setup(tmp_path):
    store = EndpointStore(tmp_path / "home")
    config = tmp_path / "tools.yaml"
    config.write_text("tools: [{name: read}]\n")
    original = store.configure(
        public_origin="https://example.com",
        port=9123,
        ngrok_bin="missing-ngrok",
        ngrok_config=tmp_path / "missing.yml",
        tools_config=config,
    )
    stale = SetupSession.open(store)
    store.save_active("old", original)
    config.unlink()
    write_json(store.runtime_path, {"state": "ready", "run_id": "old"})
    result = service.rotate(store)
    rotated = store.load()
    assert rotated.secret != original.secret
    assert rotated.model_dump(exclude={"secret"}) == original.model_dump(
        exclude={"secret"}
    )
    assert result["rotated"] and not result["running"]
    assert original.secret not in str(result) and rotated.secret not in str(result)
    assert connection(store).url == rotated.url
    assert status(store)["state"] == "stopped"
    with pytest.raises(ValueError, match="changed"):
        stale.save(original)
    assert store.load() == rotated


def test_rotate_refuses_owned_instance_even_with_stopped_runtime(tmp_path):
    store = EndpointStore(tmp_path / "home")
    store.configure(public_origin="https://example.com", tunnel="external")
    before = store.record_path.read_bytes()
    write_json(store.runtime_path, {"state": "stopped"})
    with FileLock(store.instance_lock.path):
        with pytest.raises(RuntimeError, match="stop"):
            service.rotate(store)
        assert store.record_path.read_bytes() == before
    assert not store.stop_path.exists()


@pytest.mark.parametrize("record_state", ["missing", "corrupt", "foreign"])
def test_rotate_requires_valid_existing_environment_record(tmp_path, record_state):
    store = EndpointStore(tmp_path / "home")
    if record_state != "missing":
        record = store.configure(public_origin="https://example.com")
        if record_state == "corrupt":
            store.record_path.write_text("{broken")
        else:
            write_json(
                store.record_path, {**record.model_dump(), "home_dir": "elsewhere"}
            )
    before = store.record_path.read_bytes() if store.record_path.exists() else None
    with pytest.raises(ValueError):
        service.rotate(store)
    assert (
        store.record_path.read_bytes() if store.record_path.exists() else None
    ) == before


def test_rotate_write_failure_preserves_record_and_releases_locks(
    tmp_path, monkeypatch
):
    store = EndpointStore(tmp_path / "home")
    store.configure(public_origin="https://example.com", tunnel="external")
    before = store.record_path.read_bytes()

    def fail_replace(source, target):
        raise OSError("disk write failed")

    monkeypatch.setattr("kohakuterrarium.mcp_server.records.os.replace", fail_replace)
    with pytest.raises(OSError, match="disk write failed"):
        service.rotate(store)
    assert store.record_path.read_bytes() == before
    assert not list(store.directory.glob("*.tmp"))
    with FileLock(store.command_lock.path), FileLock(store.instance_lock.path):
        pass


@pytest.mark.parametrize("diagnostic_race", [False, True])
def test_start_timeout_reaps_child_before_instance_lock_handoff(
    tmp_path, monkeypatch, diagnostic_race
):
    store = EndpointStore(tmp_path / "home")
    store.configure(public_origin="https://example.invalid", tunnel="external")
    original = subprocess.Popen
    boot_gate, boot_marker = tmp_path / "boot-gate", tmp_path / "boot-marker"
    children = []
    diagnostic_threads = []
    held, released = threading.Event(), threading.Event()
    original_release = FileLock.release

    def release_probe(lock):
        if (
            threading.current_thread().name == "mcp-status-probe"
            and lock.path == store.instance_lock.path
        ):
            held.set()
            released.wait(5)
        original_release(lock)

    monkeypatch.setattr(FileLock, "release", release_probe)

    def delayed_start(command, **kwargs):
        child = original(
            [
                sys.executable,
                "-c",
                "import sys,time; from pathlib import Path\n"
                "gate, marker = map(Path, sys.argv[1:])\n"
                "deadline = time.monotonic() + 10\n"
                "while not gate.exists() and time.monotonic() < deadline: time.sleep(.01)\n"
                "if gate.exists(): marker.write_text('started')\n",
                str(boot_gate),
                str(boot_marker),
            ],
            **kwargs,
        )
        children.append(child)
        if diagnostic_race:
            diagnostic = threading.Thread(
                target=status, args=(store,), name="mcp-status-probe"
            )
            diagnostic_threads.append(diagnostic)
            diagnostic.start()
            assert held.wait(5)
            timer = threading.Timer(2, released.set)
            diagnostic_threads.append(timer)
            timer.start()
        return child

    monkeypatch.setattr(
        "kohakuterrarium.mcp_server.service.subprocess.Popen", delayed_start
    )
    try:
        result = start(store, wait=1)
        assert stop(store)["state"] == "stopped"
        assert (
            children[0].poll() is not None
        ), "unowned child can start after stop returned"
        assert not result["running"] and result["error"]
        boot_gate.touch()
        time.sleep(0.3)
        assert not boot_marker.exists(), "the interpreter outlived its launcher"
    finally:
        boot_gate.touch()
        released.set()
        for thread in diagnostic_threads:
            thread.join(timeout=5)
        for child in children:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=5)
