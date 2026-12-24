"""Unit tests for :mod:`kohakuterrarium.studio.persistence.viewer.tree`."""

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.viewer.tree import build_tree_payload


def _store(tmp_path, name="s.kohakutr") -> SessionStore:
    return SessionStore(str(tmp_path / name))


class TestBuildTreePayload:

    def test_skips_malformed_children(self, tmp_path):
        s = _store(tmp_path)
        try:
            s.init_meta("sess", "agent", "/p", "/w", ["alice"])
            s.meta["forked_children"] = [
                "not-a-dict",
                {},  # missing session_id
                {"session_id": "real-child"},
            ]
            payload = build_tree_payload(s, "sess")
            ids = [n["id"] for n in payload["nodes"]]
            assert "real-child" in ids

        finally:
            s.close()

    def test_with_attached_agents(self, tmp_path):
        s = _store(tmp_path)
        try:
            s.init_meta("sess", "agent", "/p", "/w", ["alice"])
            s.append_event("alice:attached:reviewer:3", "x", {})
            s.flush()
            payload = build_tree_payload(s, "sess")
            attached_nodes = [n for n in payload["nodes"] if n["type"] == "attached"]
            assert len(attached_nodes) == 1
            assert attached_nodes[0]["role"] == "reviewer"
            attach_edges = [e for e in payload["edges"] if e["type"] == "attach"]
            assert len(attach_edges) == 1
        finally:
            s.close()
