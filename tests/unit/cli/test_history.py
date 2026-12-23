"""Unit tests for the history search of :mod:`kohakuterrarium.cli.history`."""

import pytest

from kohakuterrarium.cli import history as history_cli
from kohakuterrarium.cli.commands import COMMANDS, build_parser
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
    monkeypatch.setattr(history_cli, "_resolve_session", lambda query: path)

    def no_model(config):
        raise AssertionError("a session without vectors needs no model")

    monkeypatch.setattr(history_cli, "create_embedder", no_model)
    return path


def test_a_session_never_indexed_is_searched_under_filters(session, capsys):
    assert history_cli.search_cli("s", "needle") == 0
    assert "Found 3 result(s)" in capsys.readouterr().out
    history_cli.search_cli("s", "needle", types=["tool_result"])
    assert "Found 2 result(s)" in capsys.readouterr().out
    history_cli.search_cli("s", "needle", tool="bash")
    out = capsys.readouterr().out
    assert "Found 1 result(s)" in out and "tool_result:bash" in out
    assert history_cli.search_cli("s", "needle", mode="semantic") == 1
    assert "No vector index found" in capsys.readouterr().out


def test_a_running_session_is_searched_up_to_its_newest_event(session, capsys):
    history_cli.search_cli("s", "needle")
    writer = SessionStore(session, writer_lock=True)
    try:
        writer.append_event("alice", "user_input", {"content": "a later needle"})
        writer.flush()
        before = writer.load_meta()["last_active"]
        capsys.readouterr()
        assert history_cli.search_cli("s", "needle") == 0
        assert "Found 4 result(s)" in capsys.readouterr().out
        assert writer.load_meta()["last_active"] == before
    finally:
        writer.close(update_status=False)


class TestCommands:
    """``kt history``, its short forms and its former name run the same actions."""

    @staticmethod
    def _run(monkeypatch, action, *argv):
        calls = []

        def record(*args, **kwargs):
            calls.append((args, kwargs))
            return 7

        monkeypatch.setattr(history_cli, action, record)
        args = build_parser().parse_args(argv)
        assert COMMANDS[args.command](args) == 7
        return calls[0]

    def test_search_passes_every_filter(self, monkeypatch):
        flags = ["s", "q", "--mode", "fts", "--agent", "a", "-k", "3"]
        flags += ["--type", "user", "--type", "text", "--tool", "bash"]
        long = self._run(monkeypatch, "search_cli", "history", "search", *flags)
        short = self._run(monkeypatch, "search_cli", "search", *flags)
        assert long == short
        assert long == (("s", "q", "fts", "a", 3, ["user", "text"], "bash"), {})

    def test_index_passes_the_model(self, monkeypatch):
        flags = ["s", "--provider", "api", "--model", "m", "--dimensions", "64"]
        long = self._run(monkeypatch, "embedding_cli", "history", "index", *flags)
        short = self._run(monkeypatch, "embedding_cli", "embedding", *flags)
        assert long == short == (("s", "api", "m", 64), {})

    def test_rebuild_keeps_its_former_name_unlisted(self, monkeypatch):
        flags = ["s", "--vectors", "drop", "--dry-run"]
        now = self._run(monkeypatch, "rebuild_index_cli", "history", "rebuild", *flags)
        former = self._run(
            monkeypatch, "rebuild_index_cli", "memory", "rebuild", *flags
        )
        assert now == former
        assert now[0] == ("s",)
        assert now[1]["vectors"] == "drop" and now[1]["dry_run"] is True
        listed = [
            line.split()[0]
            for line in build_parser().format_help().splitlines()
            if line.startswith("    ") and line[4:5].isalpha()
        ]
        assert "history" in listed and "memory" not in listed
