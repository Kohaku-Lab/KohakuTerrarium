"""The records of a run: whose they are, and what a read of them survives."""

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.hosting.records import write_json
from kohakuterrarium.mcp_server.service import connection, status
from kohakuterrarium.utils.file import atomic

UNAVAILABLE = "Active configuration unavailable"
each_record = pytest.mark.parametrize("name", ["runtime", "active"])
only_windows = pytest.mark.skipif(
    os.name != "nt", reason="only Windows refuses a reader for a moment"
)


@pytest.fixture
def running(store):
    """The endpoint record and runtime of run ``one``, which holds its lock."""
    record = store.configure(public_origin="https://example.com", tunnel="external")
    store.save_active("one", record)
    snapshot = {"run_id": "one", "instance_id": "instance", "state": "ready"}
    write_json(store.runtime_path, snapshot)
    with store.instance_lock:
        yield record, snapshot


def _refuse(monkeypatch, path, *, times=1, meanwhile=None):
    """Refuse the next ``times`` reads of ``path``; return the refusals still to come."""
    open_file, left = Path.open, [None] * times

    def refuse(candidate, *args, **kwargs):
        if candidate != path or not left:
            return open_file(candidate, *args, **kwargs)
        left.pop()
        if meanwhile is not None:
            meanwhile()
        raise PermissionError("synthetic sharing violation")

    monkeypatch.setattr(Path, "open", refuse)
    return left


@only_windows
@each_record
def test_transient_record_read_denial_preserves_identity(
    store, running, monkeypatch, name
):
    record, snapshot = running
    left = _refuse(monkeypatch, getattr(store, f"{name}_path"))
    assert connection(store).url == record.url
    assert not left and store.runtime() == snapshot


@only_windows
@each_record
def test_read_recovery_revalidates_replaced_run_identity(
    store, running, monkeypatch, name
):
    record, snapshot = running

    def replace():
        if name == "runtime":
            write_json(store.runtime_path, {**snapshot, "run_id": "replacement"})
        else:
            store.save_active("replacement", record)

    left = _refuse(monkeypatch, getattr(store, f"{name}_path"), meanwhile=replace)
    with pytest.raises(ValueError, match=UNAVAILABLE):
        connection(store).url
    assert not left


def _unavailable(store, name):
    if name == "runtime":
        assert store.runtime() == {}
    else:
        with pytest.raises(ValueError, match=UNAVAILABLE):
            store.load_active("one")


@only_windows
@each_record
def test_permanent_record_denial_remains_bounded_and_unavailable(
    store, running, monkeypatch, name
):
    waited = []
    clock = SimpleNamespace(monotonic=lambda: sum(waited), sleep=waited.append)
    monkeypatch.setattr(atomic, "time", clock)
    _refuse(monkeypatch, getattr(store, f"{name}_path"), times=10_000)
    _unavailable(store, name)
    assert 1 <= sum(waited) < 3


@each_record
@pytest.mark.parametrize("payload", [None, "{broken", "[]", "null"])
def test_unavailable_state_is_not_replaced_with_a_previous_identity(
    store, running, name, payload
):
    path = getattr(store, f"{name}_path")
    assert connection(store).url == running[0].url
    if payload is None:
        path.unlink()
    else:
        path.write_text(payload)
    _unavailable(store, name)
    with pytest.raises(ValueError, match=UNAVAILABLE):
        connection(store).url


def test_a_change_inside_the_tools_file_asks_for_a_restart(tmp_path, store):
    tools = tmp_path / "tools.json"
    tools.write_text('{"tools": [{"name": "read"}]}')
    record = store.configure(
        public_origin="https://example.com", tunnel="external", tools_config=tools
    )
    store.save_active("one", record)
    write_json(store.runtime_path, {"run_id": "one", "state": "ready"})
    with store.instance_lock:
        assert not status(store)["restart_required"]
        for text in ('{"tools": [{"name": "python"}]}', "tools: [\n"):
            tools.write_text(text)
            snapshot = status(store)
            assert snapshot["state"] == "ready" and snapshot["restart_required"]
    assert [t.name for t in store.active_tools("one").tools] == ["read"]
