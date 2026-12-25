"""Unit tests for ``session_index.entry`` — every code path."""

from pathlib import Path


from kohakuterrarium.studio.persistence.session_index.entry import (
    SessionIndexEntry,
)
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY


def _touch(tmp_path: Path, name: str, size: int = 100) -> Path:
    p = tmp_path / name
    p.write_bytes(b"x" * size)
    return p


class TestFromMeta:

    def test_who_started_it(self, tmp_path):
        path = _touch(tmp_path, "a.kohakutr.v3")

        def entry(meta):
            return SessionIndexEntry.from_meta(
                path=path, meta=meta, preview="", has_vector_index=False
            )

        mark = {"kind": "symbiont", "id": "s1", "name": "claude"}
        assert entry({"started_by": mark}).started_by == "claude"
        # Made the user's own again, or marked before the name was kept.
        assert entry({"started_by": {}}).started_by == ""
        # The session a Gem lives in.
        assert entry({"started_by": {"kind": "gem", "id": "r"}}).started_by == ""
        assert SessionIndexEntry.from_dict(entry({}).to_dict()).started_by == ""
        kept = SessionIndexEntry.from_dict(entry({"started_by": mark}).to_dict())
        assert kept.to_listing_dict()["started_by"] == "claude"

    def test_full_meta(self, tmp_path):
        path = _touch(tmp_path, "bob.kohakutr.v2")
        meta = {
            "config_type": "terrarium",
            "config_path": "/p/cfg.yaml",
            "agents": ["bob", "carol"],
            "pwd": "/work",
            "status": "running",
            "last_active": "2026-05-01T00:00:00",
            "created_at": "2026-04-30T00:00:00",
            "format_version": 2,
            "on_node": "worker-1",
            "terrarium_name": "research_team",
            "conversation_open": True,
            "conversation_id": "conversation-123",
            "lineage": {
                "fork": {
                    "parent_session_id": "alice",
                    "fork_point": 3,
                    "kept_from": "desk",
                },
                "migration": {"source_version": 1},
            },
            "forked_children": [
                {"session_id": "child1"},
                {"session_id": "child2"},
                "raw-string-id",
            ],
        }
        e = SessionIndexEntry.from_meta(
            path=path,
            meta=meta,
            preview="hello world",
            has_vector_index=True,
        )
        assert e.config_type == "terrarium"
        assert e.agents == ["bob", "carol"]
        assert e.node_id == "worker-1"
        assert e.terrarium_name == "research_team"
        assert e.conversation_open is True
        assert e.conversation_id == "conversation-123"
        assert e.preview == "hello world"
        assert e.has_vector_index is True
        assert e.parent_session_id == "alice"
        assert e.fork_point == 3
        assert e.kept_from == "desk"
        assert SessionIndexEntry.from_dict(e.to_dict()).kept_from == "desk"
        assert e.to_listing_dict()["kept_from"] == "desk"
        older = {k: v for k, v in e.to_dict().items() if k != "kept_from"}
        assert SessionIndexEntry.from_dict(older).kept_from == ""
        assert e.migrated_from_version == 1
        # Mixed dict / string children — both pass through.
        assert e.forked_children == ["child1", "child2", "raw-string-id"]

    def test_who_left_the_session_does_not_count(self, tmp_path):
        meta = {
            "agents": ["bob", "carol", "dave"],
            MANIFEST_KEY: {
                "creatures": [{"name": "bob"}, {"name": "dave", "display_name": "Dee"}]
            },
        }
        path = _touch(tmp_path, "team.kohakutr")
        entry = SessionIndexEntry.from_meta(
            path=path, meta=meta, preview="", has_vector_index=False
        )
        assert entry.to_listing_dict()["creatures"] == ["bob", "Dee"]

    def test_lineage_non_dict_skipped(self, tmp_path):
        # Production data has been seen with ``lineage: []`` (legacy
        # rows).  Must not crash and must yield default None values.
        path = _touch(tmp_path, "x.kohakutr")
        e = SessionIndexEntry.from_meta(
            path=path,
            meta={"lineage": []},
            preview="",
            has_vector_index=False,
        )
        assert e.parent_session_id is None
        assert e.fork_point is None
        assert e.migrated_from_version is None


class TestSerialization:

    def test_from_dict_tolerates_missing_optional_fields(self):
        # An older schema row missing the optional fields must still
        # rehydrate with sensible defaults.
        bare = {
            "filename": "x.kohakutr",
            "name": "x",
            "file_mtime": 1.0,
            "file_size": 1,
            "preview": "",
            "config_path": "",
            "agents": [],
            "pwd": "",
            "config_type": "agent",
            "status": "",
            "last_active": "",
            "created_at": "",
            "format_version": 1,
            "node_id": "",
        }
        e = SessionIndexEntry.from_dict(bare)
        assert e.terrarium_name == ""
        assert e.conversation_open is False
        assert e.conversation_id is None
        assert e.has_vector_index is False
        assert e.forked_children == []
        assert e._search_rowid == 0
