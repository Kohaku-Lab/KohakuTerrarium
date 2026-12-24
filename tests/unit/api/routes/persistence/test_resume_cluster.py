"""Unit tests for persisted cluster-membership validation."""

import pytest
from fastapi import HTTPException

from kohakuterrarium.api.routes.persistence.resume import cluster as resume_cluster
from kohakuterrarium.session.store import SessionStore

A, B = {"sid": "A", "on_node": "w1"}, {"sid": "B", "on_node": "w2"}


@pytest.mark.parametrize(
    "raw", [[A, {"sid": "B"}, B], [A], "not-a-list", [A, "B"], b"no session file"]
)
def test_a_list_of_members_that_cannot_be_read_stops_the_resume(tmp_path, raw):
    """A team that is taken for one session would lose its other members."""
    path = tmp_path / "s.kohakutr"
    if isinstance(raw, bytes):
        path.write_bytes(raw)
    else:
        store = SessionStore(path)
        store.init_meta("A", "agent", "", str(tmp_path), ["A"])
        store.meta["cluster_members"] = raw
        store.close(update_status=False)
    with pytest.raises(HTTPException) as refused:
        resume_cluster.read_saved_cluster_members(path)
    assert refused.value.status_code == 422
    assert refused.value.detail["code"] == "corrupt_cluster_members"


class TestReadSavedClusterMembers:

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
