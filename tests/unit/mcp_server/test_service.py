"""Lifecycle refuses configuration mutation while an instance owns its lock."""

import subprocess
import threading
import time
from types import SimpleNamespace

import pytest

from kohakuterrarium.mcp_server import service
from kohakuterrarium.mcp_server.records import write_json
from kohakuterrarium.mcp_server.service import connection, start, status, stop
from kohakuterrarium.mcp_server.setup import SetupSession
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.interpreter import python_command
from tests.helpers.waiting import wait_until_sync


@pytest.fixture
def record(store):
    return store.configure(public_origin="https://old.example", tunnel="external")


def test_a_stale_runtime_record_is_not_a_running_server(store, record):
    write_json(
        store.runtime_path,
        {"run_id": "old", "state": "ready", "public_ready": True, "pid": 1},
    )
    snapshot = status(store)
    assert (snapshot["state"], snapshot["pid"]) == ("stopped", None)
    assert not snapshot["public_ready"]
    with store.instance_lock:
        assert start(store)["run_id"] == "old"
    assert stop(store)["state"] == "stopped"


@pytest.mark.parametrize("invalid", ["wait", "tools file"])
def test_a_restart_that_cannot_start_does_not_stop(tmp_path, store, record, invalid):
    write_json(store.runtime_path, {"run_id": "one", "state": "ready"})
    if invalid == "tools file":
        store.configure(tools_config=tmp_path / "missing.yaml")
    with store.instance_lock:
        with pytest.raises((ValueError, OSError)):
            service.restart(store, wait=0 if invalid == "wait" else 30)
    assert not store.stop_path.exists()


def test_no_other_command_comes_between_stop_and_start(store, record, monkeypatch):
    write_json(store.runtime_path, {"run_id": "one", "state": "ready"})
    outcome, released, release = [], [], FileLock.release

    def noted_release(lock):
        released.append(lock.path)
        release(lock)

    def spawn(*args, **kwargs):
        assert store.command_lock.path not in released
        raise OSError("the new server is started here")

    def restart():
        try:
            service.restart(store)
        except OSError as error:
            outcome.append(str(error))

    monkeypatch.setattr(FileLock, "release", noted_release)
    monkeypatch.setattr(subprocess, "Popen", spawn)
    worker = threading.Thread(target=restart)
    with store.instance_lock:
        worker.start()
        wait_until_sync(store.stop_path.exists, what="stop request")
        with pytest.raises(FileLockBusy):
            FileLock(store.command_lock.path).acquire()
        assert not outcome
    worker.join(timeout=20)
    assert outcome == ["the new server is started here"]


def test_corrupt_runtime_with_live_lock_reports_unknown_health(store, record):
    store.runtime_path.write_text("{broken")
    with store.instance_lock:
        snapshot = status(store)
        assert snapshot["state"] == "unresponsive"
        assert snapshot["running"] and not snapshot["public_ready"]
        for command in (stop, service.restart):
            with pytest.raises(RuntimeError, match="no process was signalled"):
                command(store)


def test_running_snapshot_survives_reconfiguration(store, record):
    store.save_active("one", record)
    write_json(
        store.runtime_path, {"run_id": "one", "state": "ready", "public_ready": True}
    )
    with store.instance_lock:
        session = SetupSession.open(store)
        session.save(session.prepare(public_origin="https://new.example", port=9000))
        snapshot = start(store)
        assert snapshot["public_origin"] == record.public_origin
        assert snapshot["port"] == record.port
        assert snapshot["restart_required"]
        assert set(snapshot["pending_changes"]) == {"public_origin", "port"}
        assert snapshot["configured"]["public_origin"] == "https://new.example"
        assert record.secret not in str(snapshot)
        assert connection(store).url == record.url
        assert connection(store, configured=True).url == store.load().url
        with pytest.raises(ValueError, match="Active configuration"):
            store.load_active("another run")
    assert connection(store).url == store.load().url


def test_a_temporary_run_is_refused_beside_a_running_setup(store, record):
    store.save_active("run", record)
    write_json(store.runtime_path, {"run_id": "run", "state": "ready"})
    with store.instance_lock:
        with pytest.raises(RuntimeError, match="stop"):
            start(store, temporary=True)
        assert start(store)["public_origin"] == record.public_origin


def test_rotate_preserves_configuration_and_invalidates_stale_setup(tmp_path, store):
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
    config.unlink()
    result = service.rotate(store)
    rotated = store.load()
    assert rotated.secret != original.secret
    assert rotated.model_copy(update={"secret": original.secret}) == original
    assert result["rotated"] and not result["running"]
    assert original.secret not in str(result) and rotated.secret not in str(result)
    with pytest.raises(ValueError, match="changed"):
        stale.save(original)
    assert store.load() == rotated


def test_rotate_refuses_owned_instance_even_with_stopped_runtime(store, record):
    write_json(store.runtime_path, {"state": "stopped"})
    with store.instance_lock:
        with pytest.raises(RuntimeError, match="stop"):
            service.rotate(store)
    assert store.load() == record and not store.stop_path.exists()


@pytest.mark.parametrize(
    ("command", "state"),
    [
        (service.rotate, "missing"),
        (service.rotate, "corrupt"),
        (service.rotate, "foreign"),
        (start, "corrupt"),
        (start, "foreign"),
    ],
)
def test_a_command_needs_the_record_of_this_environment(
    store, record, monkeypatch, command, state
):
    # A server that starts here would open a public address.
    monkeypatch.setattr(subprocess, "Popen", None)
    if state == "missing":
        store.record_path.unlink()
    elif state == "corrupt":
        store.record_path.write_text("{broken")
    else:
        foreign = {**record.model_dump(), "home_dir": "elsewhere"}
        write_json(store.record_path, foreign)
    before = store.record_path.read_bytes() if state != "missing" else None
    with pytest.raises(ValueError):
        command(store)
    assert store.record_path.exists() == (before is not None)
    assert before is None or store.record_path.read_bytes() == before


def test_rotate_write_failure_preserves_record_and_releases_locks(
    store, record, monkeypatch
):
    def fail_replace(source, target):
        raise OSError("disk write failed")

    monkeypatch.setattr("kohakuterrarium.mcp_server.records.os.replace", fail_replace)
    with pytest.raises(OSError, match="disk write failed"):
        service.rotate(store)
    assert store.load() == record
    assert not list(store.directory.glob("*.tmp"))
    with FileLock(store.command_lock.path), FileLock(store.instance_lock.path):
        pass


@pytest.mark.parametrize("probed", [False, True], ids=["", "while status looks"])
def test_start_timeout_reaps_child_before_instance_lock_handoff(
    store, record, monkeypatch, probed
):
    """The child never takes the lock; a ``status`` may hold it at that moment."""
    clock, children = [0.0], []
    refused, probe_holds = threading.Event(), threading.Event()
    acquire, release, popen = FileLock.acquire, FileLock.release, subprocess.Popen

    def sleep(seconds):
        clock[0] += seconds
        time.sleep(0.001)

    def observed_acquire(lock):
        try:
            acquire(lock)
        except FileLockBusy:
            refused.set()
            raise

    def held_release(lock):
        if threading.current_thread().name == "status":
            probe_holds.set()
            refused.wait(5)
        release(lock)

    def spawn(command, **kwargs):
        idle = [*python_command(), "-c", "import time; time.sleep(60)"]
        children.append(popen(idle, **kwargs))
        if probed:
            probe.start()
            assert probe_holds.wait(5)
        return children[0]

    probe = threading.Thread(target=status, args=(store,), name="status")
    monkeypatch.setattr(
        service,
        "time",
        SimpleNamespace(time=time.time, monotonic=lambda: clock[0], sleep=sleep),
    )
    monkeypatch.setattr(FileLock, "acquire", observed_acquire)
    monkeypatch.setattr(FileLock, "release", held_release)
    monkeypatch.setattr(subprocess, "Popen", spawn)
    try:
        result = start(store, wait=1)
        assert children[0].poll() is not None, "the child can still take the lock"
        assert not result["running"] and result["error"]
        assert refused.is_set() == probed
    finally:
        refused.set()
        if probed:
            probe.join(timeout=5)
        if children[0].poll() is None:
            children[0].kill()
        children[0].wait(timeout=5)
