"""Start, stop and restart: what they may touch while a server owns the lock, or none does."""

import subprocess
import threading
import time
from types import SimpleNamespace

import pytest

from kohakuterrarium.hosting.records import write_json
from kohakuterrarium.mcp_server import service
from kohakuterrarium.mcp_server.service import start, status, stop
from kohakuterrarium.mcp_server.setup import SetupSession
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.process.interpreter import python_command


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
    def spawn(*_args, **_options):
        assert FileLock(store.command_lock.path).is_taken()
        raise OSError("the new server starts here")

    monkeypatch.setattr(subprocess, "Popen", spawn)
    with pytest.raises(OSError, match="starts here"):
        service.restart(store)
    assert not FileLock(store.command_lock.path).is_taken()


def test_corrupt_runtime_with_live_lock_reports_unknown_health(store, record):
    store.runtime_path.write_text("{broken")
    with store.instance_lock:
        snapshot = status(store)
        assert snapshot["state"] == "unresponsive"
        assert snapshot["running"] and not snapshot["public_ready"]
        for command in (stop, service.restart):
            with pytest.raises(RuntimeError, match="no process was signalled"):
                command(store)
        # Whoever holds the lock works with this secret.
        with pytest.raises(RuntimeError, match="stop this endpoint"):
            service.rotate(store)
    assert store.load() == record


def test_a_new_secret_keeps_the_settings_and_ends_an_open_setup(store):
    before = store.configure(
        public_origin="https://old.example", port=9123, tunnel="external"
    )
    open_setup = SetupSession.open(store)
    told = str(service.rotate(store))
    after = store.load()
    assert after.secret != before.secret
    assert after.model_copy(update={"secret": before.secret}) == before
    assert before.secret not in told and after.secret not in told
    with pytest.raises(ValueError, match="changed"):
        open_setup.save(before)
    assert store.load() == after


def test_a_new_secret_the_disk_refuses_leaves_the_old_one(store, record, monkeypatch):
    def refuse(_source, _target):
        raise OSError("the disk is full")

    with monkeypatch.context() as patched:
        patched.setattr("kohakuterrarium.hosting.records.os.replace", refuse)
        with pytest.raises(OSError, match="is full"):
            service.rotate(store)
    assert store.load() == record
    assert not list(store.directory.glob("*.tmp")), "a file holds the new secret"
    assert service.rotate(store)["rotated"]


def test_a_temporary_run_is_refused_beside_a_running_setup(store, record):
    store.save_active("run", record)
    write_json(store.runtime_path, {"run_id": "run", "state": "ready"})
    with store.instance_lock:
        with pytest.raises(RuntimeError, match="stop"):
            start(store, temporary=True)
        assert start(store)["public_origin"] == record.public_origin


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


@pytest.mark.parametrize("lock_is_busy", [False, True])
def test_start_timeout_reaps_child_before_instance_lock_handoff(
    store, record, monkeypatch, lock_is_busy
):
    """The child never takes the lock; somebody else may hold it at that moment."""
    clock, children = [0.0], []
    refused, held = threading.Event(), threading.Event()
    acquire, popen = FileLock.acquire, subprocess.Popen

    def sleep(seconds):
        clock[0] += seconds
        time.sleep(0.001)

    def observed_acquire(lock):
        try:
            acquire(lock)
        except FileLockBusy:
            refused.set()
            raise

    def hold_lock():
        with FileLock(store.instance_lock.path):
            held.set()
            refused.wait(30)

    def spawn(command, **kwargs):
        idle = [*python_command(), "-c", "import time; time.sleep(60)"]
        children.append(popen(idle, **kwargs))
        if lock_is_busy:
            holder.start()
            assert held.wait(30)
        return children[0]

    holder = threading.Thread(target=hold_lock)
    monkeypatch.setattr(
        service,
        "time",
        SimpleNamespace(time=time.time, monotonic=lambda: clock[0], sleep=sleep),
    )
    monkeypatch.setattr(FileLock, "acquire", observed_acquire)
    monkeypatch.setattr(subprocess, "Popen", spawn)
    try:
        result = start(store, wait=1)
        assert children[0].poll() is not None, "the child can still take the lock"
        assert not result["running"] and result["error"]
        assert refused.is_set() == lock_is_busy
    finally:
        refused.set()
        if lock_is_busy:
            holder.join(timeout=30)
        if children[0].poll() is None:
            children[0].kill()
        children[0].wait(timeout=30)
