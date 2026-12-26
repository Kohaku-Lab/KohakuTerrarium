"""What two sessions have in common, and where they part."""

import pytest

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.viewer.diff import (
    build_diff_payload,
    merge_diff_payload,
)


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
    before = set(tmp_path.iterdir())
    with pytest.raises(NotFoundError):
        build_diff_payload(path, tmp_path / "b.kohakutr", agent=None)
    assert set(tmp_path.iterdir()) == before, "no file is made by asking"


def test_messages_that_differ_only_in_their_tool_call_part():
    def side(command, name):
        call = {"function": {"name": "bash", "arguments": command}}
        asked = {"role": "user", "content": "hi"}
        return [asked, {"role": "assistant", "tool_calls": [call]}], name, name

    out = merge_diff_payload(side("ls", "a"), side("rm", "b"))
    assert (out["identical"], out["shared_prefix_length"]) == (False, 1)
    assert (len(out["a_only"]), len(out["b_only"])) == (1, 1)
