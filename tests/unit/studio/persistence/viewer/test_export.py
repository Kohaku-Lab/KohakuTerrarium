"""Unit tests for :mod:`kohakuterrarium.studio.persistence.viewer.export`."""

import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.viewer import export as ex_mod

# ── the conversation written ─────────────────────────────────


@pytest.mark.parametrize("fmt", ["md", "html"])
def test_the_chosen_version_and_what_followed_it_are_written(tmp_path, fmt):
    store = SessionStore(tmp_path / "branches.kohakutr")
    try:
        store.init_meta("s", "agent", "p", "/w", ["alice"])

        def say(turn, branch, asked, answered, path=()):
            at = {"turn_index": turn, "branch_id": branch, "parent_branch_path": path}
            store.append_event("alice", "user_message", {"content": asked}, **at)
            store.append_event("alice", "text_chunk", {"content": answered}, **at)

        say(1, 1, "hello", "first answer")
        say(1, 2, "hello", "second answer")
        assert "second answer" in ex_mod.build_export(store, "s", fmt, "alice")[1]
        store.state["alice:branch_view"] = {"1": 1}
        say(2, 1, "go on", "after the first", [(1, 1)])
        body = ex_mod.build_export(store, "s", fmt, "alice")[1]
        assert "first answer" in body and "after the first" in body, body
        assert "second answer" not in body
    finally:
        store.close()


@pytest.mark.parametrize("fmt", ["md", "html"])
def test_a_tool_call_and_the_words_of_a_page_are_written_as_text(tmp_path, fmt):
    store = SessionStore(tmp_path / "calls.kohakutr")
    try:
        store.init_meta("s", "agent", "p", "/w", ["alice"])
        store.append_event("alice", "user_message", {"content": "<script>x</script>"})
        call = {"name": "bash", "arguments": '{"command": "ls -la"}'}
        asked = {"tool_calls": [{"id": "c1", "type": "function", "function": call}]}
        store.append_event("alice", "assistant_tool_calls", {"content": "", **asked})
        done = {"name": "bash", "call_id": "c1", "output": "a.txt"}
        store.append_event("alice", "tool_result", done)
        body = ex_mod.build_export(store, "s", fmt, "alice")[1]
        assert "bash" in body and "ls -la" in body and "a.txt" in body
        assert ("<script>x" in body) is (fmt == "md")
    finally:
        store.close()
