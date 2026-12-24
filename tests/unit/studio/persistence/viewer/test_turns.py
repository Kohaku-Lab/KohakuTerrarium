"""Unit tests for :mod:`kohakuterrarium.studio.persistence.viewer.turns`."""

from unittest.mock import MagicMock


from kohakuterrarium.studio.persistence.viewer import turns as turns_mod


def _make_store(meta=None, attached_namespaces=None, rollups=None):
    store = MagicMock()
    store.load_meta.return_value = meta or {"agents": ["alice"]}
    store.discover_attached_agents.return_value = [
        {"namespace": ns} for ns in (attached_namespaces or [])
    ]
    return store


class TestBuildTurnsPayload:

    def test_per_agent_default_uses_viewer_default(self, monkeypatch):
        store = _make_store(
            {
                "agents": ["alice", "bob"],
                "viewer_default_agent": "bob",
            }
        )
        monkeypatch.setattr(
            turns_mod,
            "rollups_or_derived",
            lambda s, a: [{"turn_index": 0}],
        )
        out = turns_mod.build_turns_payload(
            store, "x", agent=None, from_turn=None, to_turn=None, limit=10, offset=0
        )
        assert out["agent"] == "bob"
