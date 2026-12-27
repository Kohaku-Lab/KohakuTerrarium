"""What stands around a session in its tree."""

from contextlib import closing

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.viewer.tree import build_tree_payload


def test_forks_and_attached_agents(tmp_path):
    with closing(SessionStore(str(tmp_path / "s.kohakutr"))) as store:
        store.init_meta("sess", "agent", "/p", "/w", ["alice"])
        # An older KT kept the id alone.
        store.meta["forked_children"] = ["older", {}, {"session_id": "child"}]
        reviewer = "alice:attached:reviewer:3"
        store.append_event(reviewer, "x", {})
        store.flush()
        tree = build_tree_payload(store, "sess")
    nodes = {(node["id"], node["type"], node["label"]) for node in tree["nodes"]}
    assert {("child", "session", "child"), (reviewer, "attached", "reviewer")} < nodes
    edges = {(edge["from"], edge["to"], edge["type"]) for edge in tree["edges"]}
    forks = {("sess", child, "fork") for child in ("older", "child")}
    assert edges == {*forks, ("alice", reviewer, "attach")}
