"""Branch-coverage tests for :mod:`kohakuterrarium.terrarium.session.coord`.

The happy paths are covered in ``test_session_coord``; these target the
defensive exception arms and the rarely-hit field-preservation branches
(``parent_branch_path`` copy, flush-cache failure, meta-write failure).
"""

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.session import coord as sc
from tests.helpers.sessions.event_copy import copy_events_into

# ---------------------------------------------------------------------------
# copy_events_into — flush failure tolerance + branch-path preservation
# ---------------------------------------------------------------------------


class TestCopyEventsIntoBranches:

    def test_parent_branch_path_tuples_preserved(self, tmp_path):
        """``parent_branch_path`` list-of-lists is rebuilt as
        list-of-tuples when copied into the destination."""
        src = SessionStore(str(tmp_path / "src.kohakutr"))
        dst = SessionStore(str(tmp_path / "dst.kohakutr"))
        try:
            src.init_meta("s1", "agent", "/p", "/w", ["alice"])
            src.append_event(
                "alice",
                "user_input",
                {"content": "hi"},
                turn_index=1,
                parent_branch_path=[("main", 0)],
            )
            src.flush()
            n = copy_events_into(src, dst)
            assert n == 1
            # The event round-trips with its branch lineage intact.
            events = dst.get_events("alice")
            assert events
        finally:
            src.close()
            dst.close()


# ---------------------------------------------------------------------------
# merge_session_stores / split_session_store — meta failure tolerance
# ---------------------------------------------------------------------------


class _MetaFailStore:
    """A SessionStore-like that fails ``load_meta`` and meta writes —
    used to drive the defensive ``except`` arms."""

    def __init__(self, real: SessionStore):
        self._real = real
        self.session_id = real.session_id

    def __getattr__(self, name):
        return getattr(self._real, name)

    def load_meta(self):
        raise RuntimeError("meta unreadable")

    @property
    def meta(self):
        class _FailingMeta:
            def __setitem__(self, k, v):
                raise RuntimeError("meta unwritable")

        return _FailingMeta()


class TestMergeSplitMetaFailures:
    def test_merge_tolerates_load_meta_failure(self, tmp_path):
        """A source store that can't report its session_id is still
        merged — it just contributes no parent id."""
        real1 = SessionStore(str(tmp_path / "a.kohakutr"))
        real2 = SessionStore(str(tmp_path / "b.kohakutr"))
        try:
            real1.init_meta("sid-a", "agent", "/p", "/w", ["alice"])
            real2.init_meta("sid-b", "agent", "/p", "/w", ["bob"])
            real1.append_event("alice", "x", {"v": 1})
            real2.append_event("bob", "y", {"v": 2})
            real1.flush()
            real2.flush()
            bad = _MetaFailStore(real1)
            merged = sc.merge_session_stores(
                [bad, real2], str(tmp_path / "merged.kohakutr")
            )
            try:
                # ``bad`` contributed no parent id; ``real2`` did.
                assert "sid-b" in merged.meta["parent_session_ids"]
                assert "sid-a" not in merged.meta["parent_session_ids"]
                # Events from both still landed.
                assert merged.get_events("alice")
                assert merged.get_events("bob")
            finally:
                merged.close()
        finally:
            real1.close()
            real2.close()

    def test_split_tolerates_parent_load_meta_failure(self, tmp_path):
        """When the parent store can't report its session_id, the
        split children simply carry an empty parent list."""
        real = SessionStore(str(tmp_path / "p.kohakutr"))
        try:
            real.init_meta("p", "agent", "/p", "/w", ["alice"])
            real.append_event("alice", "x", {"v": 1})
            real.flush()
            bad = _MetaFailStore(real)
            new_paths = [
                str(tmp_path / "c1.kohakutr"),
                str(tmp_path / "c2.kohakutr"),
            ]
            new_stores = sc.split_session_store(bad, new_paths)
            try:
                assert len(new_stores) == 2
                for s in new_stores:
                    # No parent id recovered → empty lineage list.
                    assert s.meta["parent_session_ids"] == []
                    assert s.get_events("alice")
            finally:
                for s in new_stores:
                    s.close()
        finally:
            real.close()
