"""The file a fork of a session goes to, and what a fork may not cut through."""

import pytest

from kohakuterrarium.session.errors import ForkNotStableError
from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.session.session import Session
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION


@pytest.mark.parametrize("parent", ["alice.kohakutr", "alice.kohakutr.v2"])
@pytest.mark.parametrize("name", ["branch", None])
async def test_a_fork_lies_beside_its_parent(tmp_path, parent, name):
    store = SessionStore(tmp_path / parent)
    store.init_meta("sess", "agent", "/p", "/w", ["alice"])
    store.append_event("alice", "user_message", {"content": "hi"})
    children = []
    try:
        for _ in range(1 if name else 2):
            children.append(await Session(store).fork(at_event_id=1, name=name))
        paths = {child.path for child in children}
        assert len(paths) == len(children)
        for child in children:
            assert child.store.get_events("alice")[0]["content"] == "hi"
            path = tmp_path / child.path
            assert path.parent == tmp_path and path.name.endswith(f"-v{FORMAT_VERSION}")
            stem = normalize_session_stem(path)
            assert stem == "alice-branch" if name else stem.startswith("alice-")
    finally:
        for one in (store, *(child.store for child in children)):
            one.close(update_status=False)


class _Running:
    """An agent whose executor has one call under way."""

    def __init__(self, job):
        self.executor = self
        self.job = job

    def list_pending_jobs(self):
        return [self.job]


@pytest.mark.parametrize("key", ["call_id", "job_id"])
async def test_a_fork_does_not_cut_through_a_running_call(tmp_path, key):
    store = SessionStore(tmp_path / "s.kohakutr")
    store.append_event("alice", "tool_call", {"name": "bash", key: "c1"})
    try:
        with pytest.raises(ForkNotStableError, match="c1"):
            await Session(store, agent=_Running({key: "c1"})).fork(at_event_id=1)
    finally:
        store.close(update_status=False)
