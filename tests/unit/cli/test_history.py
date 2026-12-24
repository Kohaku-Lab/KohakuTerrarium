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
    monkeypatch.setattr(history_cli, "resolve_session", lambda query: path)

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


@pytest.mark.parametrize(
    ("action", "ways", "options", "handed_on"),
    [
        (
            "search_cli",
            ("history search", "search"),
            "s q --mode fts --agent a -k 3 --type user --type text --tool bash",
            ("s", "q", "fts", "a", 3, ["user", "text"], "bash"),
        ),
        (
            "embedding_cli",
            ("history index", "embedding"),
            "s --provider api --model m --dimensions 64",
            ("s", "api", "m", 64),
        ),
        (
            "rebuild_index_cli",
            ("history rebuild", "memory rebuild"),
            "s --vectors drop --dry-run",
            ("s",),
        ),
    ],
)
def test_the_short_and_the_former_names_do_the_same(
    monkeypatch, action, ways, options, handed_on
):
    calls = []
    monkeypatch.setattr(
        history_cli, action, lambda *args, **more: calls.append((args, more)) or 7
    )
    for way in ways:
        args = build_parser().parse_args([*way.split(), *options.split()])
        assert COMMANDS[args.command](args) == 7
    assert calls[0] == calls[1] and calls[0][0] == handed_on
    if action == "rebuild_index_cli":
        assert (calls[0][1]["vectors"], calls[0][1]["dry_run"]) == ("drop", True)
