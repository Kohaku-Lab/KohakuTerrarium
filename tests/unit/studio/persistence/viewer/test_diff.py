"""What two sessions have in common, and where they part."""

import pytest

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.viewer.diff import (
    build_diff_payload,
    merge_diff_payload,
)


class TestBuildDiffPayload:
    def _seed(self, path, messages):
        s = SessionStore(str(path))
        try:
            s.init_meta("sess", "agent", "/p", "/w", ["alice"])
            for content in messages:
                s.append_event("alice", "user_message", {"content": content})
            s.flush()
        finally:
            s.close()

    def test_diverging_sessions(self, tmp_path):
        a = tmp_path / "a.kohakutr"
        b = tmp_path / "b.kohakutr"
        self._seed(a, ["hi", "then-a"])
        self._seed(b, ["hi", "then-b"])
        out = build_diff_payload(a, b, agent=None)
        assert out["identical"] is False
        assert out["shared_prefix_length"] == 1
        assert len(out["a_only"]) == 1
        assert len(out["b_only"]) == 1


def test_the_agent_that_is_compared(tmp_path):
    """Who was asked for, else who was attached last, else the first one."""
    path, attached = tmp_path / "a.kohakutr", "alice:attached:rev:0"
    store = SessionStore(path)
    store.init_meta("sess", "agent", "/p", "/w", ["alice", "bob"])
    store.append_event(attached, "user_message", {"content": "hi"})
    store.close()

    def compared(agent=None):
        return build_diff_payload(path, path, agent=agent)["a"]["agent"]

    assert (compared(), compared("bob")) == ("alice", "bob")
    store = SessionStore(path)
    store.set_viewer_default_agent(attached)
    store.close()
    assert compared() == attached
    with pytest.raises(NotFoundError):
        compared("ghost")


def test_a_file_that_is_not_there_is_not_made(tmp_path):
    TestBuildDiffPayload()._seed(tmp_path / "a.kohakutr", ["hi"])
    before = set(tmp_path.iterdir())
    with pytest.raises(NotFoundError):
        build_diff_payload(tmp_path / "a.kohakutr", tmp_path / "b.kohakutr", agent=None)
    assert set(tmp_path.iterdir()) == before


class TestMergeDiffPayload:
    def test_messages_that_differ_only_in_their_tool_call_part(self):
        def side(command, name):
            call = {"function": {"name": "bash", "arguments": command}}
            asked = {"role": "user", "content": "hi"}
            return [asked, {"role": "assistant", "tool_calls": [call]}], name, name

        out = merge_diff_payload(side("ls", "a"), side("rm", "b"))
        assert (out["identical"], out["shared_prefix_length"]) == (False, 1)
        assert (len(out["a_only"]), len(out["b_only"])) == (1, 1)
