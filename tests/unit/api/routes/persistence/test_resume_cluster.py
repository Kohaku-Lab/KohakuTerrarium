"""Unit tests for persisted cluster-membership validation."""

import pytest
from fastapi import HTTPException

from kohakuterrarium.api.routes.persistence.resume import cluster as resume_cluster
from kohakuterrarium.session.store import SessionStore


class _ExistingPath:
    def exists(self) -> bool:
        return True


class TestReadSavedClusterMembers:
    def test_absent_membership_is_single_session(self, monkeypatch):
        monkeypatch.setattr(resume_cluster, "read_session_meta", lambda _path: {})

        assert resume_cluster.read_saved_cluster_members(_ExistingPath()) is None

    @pytest.mark.parametrize(
        "raw",
        [
            [
                {"sid": "A", "on_node": "worker-a"},
                {"sid": "B"},
                {"sid": "C", "on_node": "worker-c"},
            ],
            [
                {"sid": "A", "on_node": "worker-a"},
                {"sid": "B"},
            ],
            [{"sid": "A", "on_node": "worker-a"}],
            "not-a-list",
        ],
    )
    def test_malformed_membership_fails_closed(self, monkeypatch, raw):
        monkeypatch.setattr(
            resume_cluster,
            "read_session_meta",
            lambda _path: {"cluster_members": raw},
        )

        with pytest.raises(HTTPException) as exc_info:
            resume_cluster.read_saved_cluster_members(_ExistingPath())

        assert exc_info.value.status_code == 422
        assert exc_info.value.detail["code"] == "corrupt_cluster_members"

    def test_unreadable_membership_fails_closed(self, monkeypatch):
        def unreadable(_path):
            raise RuntimeError("corrupt metadata")

        monkeypatch.setattr(resume_cluster, "read_session_meta", unreadable)

        with pytest.raises(HTTPException) as exc_info:
            resume_cluster.read_saved_cluster_members(_ExistingPath())

        assert exc_info.value.status_code == 422
        assert exc_info.value.detail["code"] == "corrupt_cluster_members"

    def test_non_object_metadata_fails_closed(self, monkeypatch):
        monkeypatch.setattr(
            resume_cluster,
            "read_session_meta",
            lambda _path: None,
        )

        with pytest.raises(HTTPException) as exc_info:
            resume_cluster.read_saved_cluster_members(_ExistingPath())

        assert exc_info.value.status_code == 422
        assert exc_info.value.detail["code"] == "corrupt_cluster_members"

    def test_complete_membership_is_preserved(self, monkeypatch):
        raw = [
            {"sid": "A", "on_node": "worker-a"},
            {"sid": "B", "on_node": "worker-b"},
            {"sid": "C", "on_node": "worker-c"},
        ]
        monkeypatch.setattr(
            resume_cluster,
            "read_session_meta",
            lambda _path: {"cluster_members": raw},
        )

        members = resume_cluster.read_saved_cluster_members(_ExistingPath())

        assert members == [
            resume_cluster.ClusterMember(sid="A", on_node="worker-a"),
            resume_cluster.ClusterMember(sid="B", on_node="worker-b"),
            resume_cluster.ClusterMember(sid="C", on_node="worker-c"),
        ]

    def test_membership_that_names_live_graphs_reads_as_the_saved_sessions(
        self, tmp_path
    ):
        """A mirror of a resumed graph records the session it came from."""
        live = [
            {"sid": "live-a", "on_node": "w1"},
            {"sid": "live-b", "on_node": "w2"},
        ]
        for name, sid in (
            ("a", "a"),
            ("b", "b"),
            ("live-a", "a"),
            ("live-b", "b"),
            ("other", "other"),
        ):
            store = SessionStore(tmp_path / f"{name}.kohakutr")
            store.init_meta(sid, "agent", "/cfg", str(tmp_path), [sid])
            store.meta["cluster_members"] = live
            store.close(update_status=False)

        def read(name):
            members = resume_cluster.read_saved_cluster_members(
                tmp_path / f"{name}.kohakutr"
            )
            return [(m.sid, m.on_node) for m in members]

        assert read("a") == read("b") == [("a", "w1"), ("b", "w2")]
        # A file that belongs to neither member keeps what it recorded.
        assert read("other") == [("live-a", "w1"), ("live-b", "w2")]


class TestDeletedMembers:
    @staticmethod
    def _left(names, saved, requested=None):
        return resume_cluster.without_deleted(
            requested,
            saved,
            primary_sid="a",
            find=lambda name: name if name in names else None,
        )

    def test_a_deleted_member_is_left_out_of_both_lists(self):
        a, b, c = (
            resume_cluster.ClusterMember(sid=sid, on_node="w1", file=file)
            for sid, file in (("a", "gone too"), ("b", "renamed"), ("c", ""))
        )
        assert self._left({"renamed"}, [a, b, c], [c, b, a]) == ([b, a], [a, b])
        assert self._left({"renamed"}, [a, b, c]) == (None, [a, b])
        assert self._left({"renamed", "c"}, [a, b, c], [a]) == ([a], [a, b, c])

    def test_a_team_with_one_member_left_resumes_alone(self):
        members = [resume_cluster.ClusterMember(sid=s, on_node="w1") for s in "ab"]
        assert self._left(set(), members, members) == (None, None)

    def test_a_requested_member_the_team_never_had_stays_an_error(self):
        members = [resume_cluster.ClusterMember(sid=s, on_node="w1") for s in "ab"]
        assert self._left({"a"}, None, members) == (members, None)
