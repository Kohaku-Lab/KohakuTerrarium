"""Ingress settings and run records: whose they are, and what a read of them survives."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.mcp_server import records
from kohakuterrarium.mcp_server.endpoint import EndpointStore
from kohakuterrarium.mcp_server.records import write_json
from kohakuterrarium.mcp_server.service import connection_url, status

UNAVAILABLE = "Active configuration unavailable"
each_record = pytest.mark.parametrize("name", ["runtime", "active"])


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


@each_record
def test_transient_record_read_denial_preserves_identity(
    store, running, monkeypatch, name
):
    record, snapshot = running
    left = _refuse(monkeypatch, getattr(store, f"{name}_path"))
    assert connection_url(store) == record.url
    assert not left and store.runtime() == snapshot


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
        connection_url(store)
    assert not left


def _unavailable(store, name):
    if name == "runtime":
        assert store.runtime() == {}
    else:
        with pytest.raises(ValueError, match=UNAVAILABLE):
            store.load_active("one")


@each_record
def test_permanent_record_denial_remains_bounded_and_unavailable(
    store, running, monkeypatch, name
):
    waited = []
    clock = SimpleNamespace(monotonic=lambda: sum(waited), sleep=waited.append)
    monkeypatch.setattr(records, "time", clock)
    _refuse(monkeypatch, getattr(store, f"{name}_path"), times=10_000)
    _unavailable(store, name)
    assert 1 <= sum(waited) < 2


@each_record
@pytest.mark.parametrize("payload", [None, "{broken", "[]", "null"])
def test_unavailable_state_is_not_replaced_with_a_previous_identity(
    store, running, name, payload
):
    path = getattr(store, f"{name}_path")
    assert connection_url(store) == running[0].url
    if payload is None:
        path.unlink()
    else:
        path.write_text(payload)
    _unavailable(store, name)
    with pytest.raises(ValueError, match=UNAVAILABLE):
        connection_url(store)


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


def test_identity_reuse_partial_update_and_corruption(store):
    first = store.configure(public_origin="https://example.com", tunnel="external")
    assert store.configure() == first
    changed = store.configure(public_origin="https://another.example", port=9900)
    assert changed.model_dump() == {
        **first.model_dump(),
        "public_origin": "https://another.example",
        "port": 9900,
    }
    store.record_path.write_text("{broken")
    with pytest.raises(ValueError, match="Invalid saved"):
        store.configure()
    assert store.record_path.read_text() == "{broken"


@pytest.mark.parametrize(
    "options",
    [
        {},
        {"public_origin": "http://example.com"},
        {"public_origin": "https://user:password@example.com"},
        {"public_origin": "https://example.com/mcp/x"},
        {"public_origin": "https://example.com", "port": 0},
    ],
    ids=["no origin", "not https", "credentials", "a path", "no port"],
)
def test_an_invalid_first_setup_saves_nothing(store, options):
    with pytest.raises(ValueError):
        store.configure(**options)
    assert not store.record_path.exists()


def test_the_record_of_another_configuration_folder_is_refused(tmp_path, store):
    record = store.configure(public_origin="https://example.com")
    assert record.tunnel == "ngrok" and len(record.secret) >= 43
    other = EndpointStore(tmp_path / "other")
    with pytest.raises(ValueError, match="setup"):
        other.load()
    write_json(other.record_path, record.model_dump())
    before = other.record_path.read_bytes()
    with pytest.raises(ValueError, match="Invalid saved"):
        other.configure()
    assert other.record_path.read_bytes() == before
