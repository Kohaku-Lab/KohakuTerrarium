"""A session that goes on on another machine, or a team on several.

The machines are stood in for by ``_Machines``: it records what the host asks of each
one and answers it. What a real worker does with it is in the journeys.
"""

import asyncio
import copy
import re
from concurrent.futures import CancelledError
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.deps import get_service_factory, resolve_request_session_dir
from kohakuterrarium.api.routes.persistence.resume import resume as resume_mod
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.sessions.registry import meta_for

TEAM = [{"sid": "sid-a", "on_node": "w1"}, {"sid": "sid-b", "on_node": "w2"}]


class _Machines:
    """The workers ``w1`` and ``w2``; ``answers[(node, request)]`` replaces an answer."""

    def __init__(self):
        self.asked: list[tuple[str, str, dict]] = []
        self.answers: dict[tuple[str, str], object] = {}

    def expect(self, *_request, within):
        return SimpleNamespace(close=lambda: None)

    async def request(self, *, to_node, namespace, type, body, timeout):
        self.asked.append((to_node, type, body))
        answer = self.answers.get((to_node, type), self._usual(to_node, type, body))
        if isinstance(answer, BaseException):
            raise answer
        return answer

    @staticmethod
    def _usual(node, type, body):
        match type:
            case "write_begin":
                return {"transfer_id": "t", "chunk_size": 262144}
            case "stat":
                return {"stat": {"path": f"C:/worker/{body['path']}"}}
            case "workspace_preflight" | "resume_preflight" | "preflight":
                return {"legacy": False, "ready": True, "members": [], "gaps": []}
            case "resume":
                meta = {"agents": [f"agent-{node}"], "config_type": "agent"}
                one = {"creature_id": f"cid-{node}", "name": f"agent-{node}"}
                sid = f"new-{node}"
                return {"session_id": sid, "meta": meta, "creatures": [one]}
        return {"ok": True}

    def of(self, type: str) -> list[tuple[str, dict]]:
        return [(node, body) for node, asked, body in self.asked if asked == type]


class _Service:
    mirror = None

    def __init__(self, host):
        self.host = host
        self.nodes = ("w1", "w2")
        self.links: set = set()
        self.link_error: BaseException | None = None
        self.roster_error: BaseException | None = None
        self._remotes: dict = {}
        self._home = {"cid-w1": "old-node", "unrelated": "w9"}

    def connected_nodes(self):
        return self.nodes

    async def list_creatures(self, *, nodes=None):
        resumed = self.host.of("resume")
        self._home |= {f"cid-{node}": node for node, _body in resumed}
        if resumed and self.roster_error:
            raise self.roster_error
        return tuple(
            SimpleNamespace(
                creature_id=f"cid-{node}",
                name=f"agent-{node}",
                graph_id=f"new-{node}",
                is_running=True,
                is_privileged=True,
            )
            for node, _body in resumed
        )

    async def connect(self, sender, receiver, *, channel=None, into=None):
        self.links.add(frozenset((sender, receiver)))
        if self.link_error:
            raise self.link_error
        return SimpleNamespace(channel=channel or "auto", graph_id=sender)

    async def disconnect(self, sender, receiver, *, channel=None):
        self.links.discard(frozenset((sender, receiver)))
        return SimpleNamespace(channels=[channel] if channel else [])


@pytest.fixture
def kt(tmp_path, monkeypatch):
    """``kt.save(sid)`` saves a session; ``kt.resume(name, **json)`` asks for it."""
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    host = _Machines()
    service = _Service(host)
    app = FastAPI()
    app.state.lab_mode = "standalone"
    app.dependency_overrides[get_service_factory] = lambda: lambda: service
    app.dependency_overrides[resolve_request_session_dir] = lambda: tmp_path
    app.include_router(resume_mod.router, prefix="/sessions")
    client = TestClient(app)

    def save(sid, name=None, **meta):
        store = SessionStore(tmp_path / f"{name or sid}.kohakutr")
        store.init_meta(sid, "agent", "", str(tmp_path), [sid])
        for key, value in meta.items():
            store.meta[key] = value
        store.close(update_status=False)

    def resume(name, **json):
        """The answer, ``None`` when the resume was cancelled."""
        asked = {"on_node": "w1"} | json
        try:
            return client.post(f"/sessions/{name}/resume", json=asked)
        except CancelledError:
            return None

    return SimpleNamespace(
        host=host, service=service, folder=tmp_path, save=save, resume=resume
    )


def test_what_the_worker_says_of_the_session_is_the_answer(kt):
    kt.save("x")
    meta = {"config_type": "agent", "terrarium_name": "saved-name", "agents": ["al"]}
    kt.host.answers["w1", "resume"] = {
        "session_id": "sid",
        "meta": meta | {"pwd": "", "conversation_id": "talk"},
        "creatures": [{"creature_id": "cid-al", "name": "al", "running": True}],
        "pwd_exists": False,
    }
    answer = kt.resume("x", pwd="/new/dir")
    assert answer.status_code == 200, answer.text
    told = answer.json()
    assert (told["instance_id"], told["type"], told["on_node"]) == (
        "sid",
        "agent",
        "w1",
    )
    assert told["session_name"] == "saved-name"
    assert told["session"]["pwd_exists"] is False
    [(node, asked)] = kt.host.of("resume")
    assert (node, asked["pwd_override"]) == ("w1", "/new/dir")
    known = meta_for(kt.service)["sid"]
    assert known["conversation_id"] == "talk"
    assert known["creature_ids"] == ["cid-al"]
    assert known["remote_session_path"] == asked["path"]


@pytest.mark.parametrize(
    "request_, answer, begun",
    [
        ("write_begin", RuntimeError("the line is down"), False),
        ("stat", {"error": {"message": "no write"}}, False),
        ("stat", {"ok": True}, False),
        ("stat", asyncio.CancelledError(), False),
        ("resume", {"error": {"message": "bad resume"}}, True),
        ("resume", RuntimeError("the worker failed"), True),
        ("resume", {"meta": {}}, True),
    ],
    ids=[
        "line",
        "stat refused",
        "no path",
        "cancelled",
        "refused",
        "raised",
        "no session",
    ],
)
def test_a_failed_resume_leaves_nothing_on_the_worker(kt, request_, answer, begun):
    """Its copy there is taken away, and one that may run already is undone."""
    kt.save("x")
    kt.host.answers["w1", request_] = answer
    failed = kt.resume("x")
    assert failed is None or failed.status_code == 502
    assert meta_for(kt.service) == {}
    if begun:
        [(_node, asked)] = kt.host.of("resume")
        undone = {"session_path": asked["path"], "resume_token": asked["resume_token"]}
        assert kt.host.of("rollback_resume") == [("w1", undone)]
        return
    assert kt.host.of("resume") == []
    if request_ == "stat":
        gone = [body["path"] for _node, body in kt.host.of("delete")]
        assert any(re.fullmatch(r"resume/[0-9a-f]{32}", path) for path in gone)


def test_a_team_goes_on_on_all_its_machines_and_is_linked_again(kt):
    """Also when the file of the one asked for was renamed since."""
    team = [TEAM[0] | {"file": "renamed"}, TEAM[1]]
    kt.save("sid-a", "renamed", cluster_members=team)
    kt.save("sid-b", cluster_members=team)
    answer = kt.resume("renamed")
    assert answer.status_code == 200, answer.text
    assert answer.json()["instance_id"] == "new-w1"
    assert sorted(node for node, _body in kt.host.of("resume")) == ["w1", "w2"]
    assert kt.service.links == {frozenset(("cid-w1", "cid-w2"))}
    known = meta_for(kt.service)
    assert known["new-w1"]["creature_ids"] == ["cid-w1"]
    assert known["new-w2"]["creature_ids"] == ["cid-w2"]


@pytest.mark.parametrize("fault", ["second machine", "link"])
def test_a_team_goes_on_whole_or_not_at_all(kt, fault):
    kt.save("sid-a", cluster_members=TEAM)
    kt.save("sid-b", cluster_members=TEAM)
    if fault == "link":
        kt.service.link_error = RuntimeError("no link")
    else:
        kt.host.answers["w2", "resume"] = RuntimeError("second resume failed")
    assert kt.resume("sid-a").status_code == 502
    [second, first] = kt.host.of("rollback_resume")
    assert first == ("w1", {"graph_id": "new-w1"})
    assert second[0] == "w2"
    if fault == "link":
        assert second[1] == {"graph_id": "new-w2"}
    else:
        [asked] = [body for node, body in kt.host.of("resume") if node == "w2"]
        assert second[1]["resume_token"] == asked["resume_token"]
    assert meta_for(kt.service) == {}
    assert kt.service.links == set()


@pytest.mark.parametrize(
    "case, status, says",
    [
        ("a machine is away", 404, "w2"),
        ("a member twice", 400, "unique"),
        ("a member left out", 400, "every persisted cluster member"),
        ("no list of members", 422, "corrupt_cluster_members"),
        ("a workspace half moved", 409, "partial_dirty"),
        ("no such session", 404, ""),
    ],
)
def test_what_can_not_go_on_is_refused_before_any_machine_is_asked(
    kt, case, status, says
):
    json = {}
    kt.save("sid-b")
    match case:
        case "a machine is away":
            kt.save("sid-a")
            kt.service.nodes = ("w1",)
            json = {"members": TEAM}
        case "a member twice":
            kt.save("sid-a")
            json = {"members": [TEAM[0], TEAM[0] | {"on_node": "w2"}]}
        case "a member left out":
            kt.save("sid-a", cluster_members=TEAM)
            json = {"members": TEAM[:1]}
        case "no list of members":
            kt.save("sid-a", cluster_members="lost")
        case "a workspace half moved":
            state = {"status": "partial_dirty"}
            kt.save("sid-a", workspace_resume_state=state, live_graph_manifest={})
    answer = kt.resume("sid-a", **json)
    assert answer.status_code == status, answer.text
    assert says in answer.text
    assert kt.host.asked == []


def test_no_member_goes_on_before_the_folders_of_all_are_there(kt):
    kt.save("sid-a", cluster_members=TEAM)
    kt.save("sid-b", cluster_members=TEAM)
    gaps = {"legacy": False, "ready": False, "members": [], "gaps": [{"path": "/x"}]}
    kt.host.answers["w2", "workspace_preflight"] = gaps
    assert kt.resume("sid-a").status_code == 409
    assert kt.host.of("workspace_preflight") and kt.host.of("write_begin") == []


@pytest.mark.parametrize("team", [False, True])
def test_a_cancelled_resume_puts_back_what_the_host_knew(kt, team):
    kt.save("sid-a", **({"cluster_members": TEAM} if team else {}))
    kt.save("sid-b", cluster_members=TEAM)
    before = {"new-w1": {"name": "before"}, "unrelated": {"name": "keep"}}
    meta_for(kt.service).update(copy.deepcopy(before))
    homes = dict(kt.service._home)
    kt.service.roster_error = asyncio.CancelledError()
    assert kt.resume("sid-a") is None
    assert meta_for(kt.service) == before
    assert kt.service._home == homes
    undone = [("w2", {"graph_id": "new-w2"})] if team else []
    undone.append(("w1", {"graph_id": "new-w1"}))
    assert kt.host.of("rollback_resume") == undone
