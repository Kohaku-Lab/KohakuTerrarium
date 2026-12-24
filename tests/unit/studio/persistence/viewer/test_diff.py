"""What two sessions have in common, and where they part."""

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


class TestMergeDiffPayload:
    def test_messages_that_differ_only_in_their_tool_call_part(self):
        def side(command, name):
            call = {"function": {"name": "bash", "arguments": command}}
            asked = {"role": "user", "content": "hi"}
            return [asked, {"role": "assistant", "tool_calls": [call]}], name, name

        out = merge_diff_payload(side("ls", "a"), side("rm", "b"))
        assert (out["identical"], out["shared_prefix_length"]) == (False, 1)
        assert (len(out["a_only"]), len(out["b_only"])) == (1, 1)
