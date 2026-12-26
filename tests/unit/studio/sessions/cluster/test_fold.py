"""A team on several machines is one session, in the lists and in its files."""

import pytest

from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.stop import remote
from kohakuterrarium.terrarium.multi_node.record import HostRecord


class _Workers:
    """A service with two connected workers and the teams they form."""

    def __init__(self, *team):
        self._cluster_links = {frozenset(team)} if team else set()

    def connected_nodes(self):
        return {"w1", "w2"}


@pytest.mark.parametrize(
    ("began", "home"), [(("1", "2"), "ga"), (("2", "1"), "gb"), (("", "1"), "gb")]
)
def test_a_team_on_other_machines_is_where_it_began(began, home):
    svc = _Workers(("w1", "ga"), ("w2", "gb"))
    metas = lifecycle.meta_for(svc)
    for sid, node, at in (("ga", "w1", began[0]), ("gb", "w2", began[1])):
        metas[sid] = {"name": sid, "on_node": node, "pwd": f"/{sid}", "created_at": at}
    session = lifecycle.get_session(svc, "gb")
    (listing,) = lifecycle.list_sessions(svc)
    # Its id and name stay those of the first one.
    assert (session.session_id, session.name) == ("ga", "ga")
    assert (session.home_node, session.pwd) == (metas[home]["on_node"], f"/{home}")
    assert (listing.session_id, listing.node_id) == ("ga", session.home_node)


def test_a_team_shows_the_creatures_whose_machine_is_there():
    svc = _Workers(("w1", "ga"), ("away", "gb"))
    for sid, node in (("ga", "w1"), ("gb", "away")):
        known = {"name": sid, "on_node": node, "creature_id": f"{sid}-1"}
        lifecycle.meta_for(svc)[sid] = known
    shown = lifecycle.get_session(svc, "ga").creatures
    assert [one["creature_id"] for one in shown] == ["ga-1"]


def test_a_team_is_listed_once_its_absent_members_are_known():
    """Until then it would stand beside the saved session of the whole team."""
    svc = _Workers()
    svc._record = HostRecord()
    lifecycle.meta_for(svc)["gb"] = {"name": "b", "on_node": "w2"}
    with svc._record.assembles({"gb"}):
        assert lifecycle.list_sessions(svc) == []
    assert [one.session_id for one in lifecycle.list_sessions(svc)] == ["gb"]


def test_each_newest_file_of_a_team_names_its_members(tmp_path):
    """A member resumed from a file is known by the session in it, whatever the file is
    called; the files in the old format stay as they are."""
    mirror_dir = tmp_path / "mirror"
    mirror_dir.mkdir()
    resumed, copy = tmp_path / "renamed.kohakutr", mirror_dir / "gb.kohakutr"
    newest = []
    for path, sid in ((resumed, "sa"), (copy, "gb")):
        newest.append(path.with_name(f"{path.name}-v{FORMAT_VERSION}"))
        for file, version in ((path, 3), (newest[-1], FORMAT_VERSION)):
            store = SessionStore(file)
            store.meta["format_version"] = version
            store.init_meta(sid, "agent", "/cfg", str(tmp_path), ["a"])
            store.close(update_status=False)
    service = _Workers(("w1", "live"), ("w2", "gb"))
    entry = {"resumed_from": str(resumed), "remote_session_path": "/w1/live"}
    remote.persist_cluster_members_to_mirror(
        service, "live", mirror_dir, {"live": entry}
    )
    for path in (resumed, copy):
        assert "cluster_members" not in read_session_meta(path)
    marked = [read_session_meta(path) for path in newest]
    for meta in marked:
        named = {(m["sid"], m["on_node"]) for m in meta["cluster_members"]}
        assert named == {("sa", "w1"), ("gb", "w2")}
    assert marked[0]["conversation_id"] == marked[1]["conversation_id"]
