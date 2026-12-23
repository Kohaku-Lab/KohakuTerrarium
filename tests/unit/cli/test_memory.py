"""Unit tests for the history search of :mod:`kohakuterrarium.cli.memory`."""

import pytest

from kohakuterrarium.cli import memory as memory_cli
from kohakuterrarium.session.store import SessionStore


@pytest.fixture
def session(tmp_path, monkeypatch):
    path = tmp_path / "s.kohakutr"
    store = SessionStore(path)
    store.init_meta("s", "agent", "", str(tmp_path), ["alice"])
    store.append_event("alice", "user_input", {"content": "find the needle"})
    store.append_event("alice", "tool_result", {"name": "bash", "output": "needle 1"})
    store.append_event("alice", "tool_result", {"name": "read", "output": "needle 2"})
    store.close(update_status=False)
    monkeypatch.setattr(memory_cli, "_resolve_session", lambda query: path)

    def no_model(config):
        raise AssertionError("a session without vectors needs no model")

    monkeypatch.setattr(memory_cli, "create_embedder", no_model)
    return path


def test_a_session_never_indexed_is_searched_under_filters(session, capsys):
    assert memory_cli.search_cli("s", "needle") == 0
    assert "Found 3 result(s)" in capsys.readouterr().out
    memory_cli.search_cli("s", "needle", types=["tool_result"])
    assert "Found 2 result(s)" in capsys.readouterr().out
    memory_cli.search_cli("s", "needle", tool="bash")
    out = capsys.readouterr().out
    assert "Found 1 result(s)" in out and "tool_result:bash" in out
    assert memory_cli.search_cli("s", "needle", mode="semantic") == 1
    assert "No vector index found" in capsys.readouterr().out


def test_a_running_session_is_searched_up_to_its_newest_event(session, capsys):
    memory_cli.search_cli("s", "needle")
    writer = SessionStore(session, writer_lock=True)
    try:
        writer.append_event("alice", "user_input", {"content": "a later needle"})
        writer.flush()
        before = writer.load_meta()["last_active"]
        capsys.readouterr()
        assert memory_cli.search_cli("s", "needle") == 0
        assert "Found 4 result(s)" in capsys.readouterr().out
        assert writer.load_meta()["last_active"] == before
    finally:
        writer.close(update_status=False)
