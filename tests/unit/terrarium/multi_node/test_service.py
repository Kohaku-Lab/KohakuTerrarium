"""Unit tests for :mod:`kohakuterrarium.terrarium.multi_node.service`.

Constructed via ``__new__`` so that fake worker services stand in without a real
HostEngine / StreamDemux. Most tests have no engine on this computer.
"""

import inspect

import pytest

from kohakuterrarium.terrarium.drive.multi_node.homes import DriveRouteCache
from kohakuterrarium.terrarium.events import (
    ConnectionResult,
    DisconnectionResult,
)
from kohakuterrarium.terrarium.multi_node.group.host import GroupHost
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.terrarium.multi_node.names import NodeNames
from kohakuterrarium.terrarium.multi_node.record import HostRecord
from kohakuterrarium.terrarium.multi_node.sending import MessagesToWorkers
from kohakuterrarium.terrarium.multi_node.team import TeamSync
from kohakuterrarium.terrarium.multi_node.service import (
    MultiNodeTerrariumService,
)
from kohakuterrarium.terrarium.service.service import CreatureInfo
from kohakuterrarium.terrarium.graph.topology import ChannelInfo

# ── fakes ─────────────────────────────────────────────────────────


class _FakeService:
    """Stand-in for LocalTerrariumService / RemoteTerrariumService."""

    def __init__(
        self,
        *,
        node_id="_host",
        creatures=(),
        graphs=(),
        channels_by_graph=None,
    ):
        self.node_id = node_id
        self.engine = object()
        self._creatures = list(creatures)
        self._graphs = list(graphs)
        self._channels_by_graph = channels_by_graph or {}
        self.calls: list[tuple] = []
        self._add_creature_response = None

    async def list_creatures(self):
        return tuple(self._creatures)

    async def get_creature_info(self, cid):
        for c in self._creatures:
            if c.creature_id == cid:
                return c
        return None

    async def list_graphs(self):
        return tuple(self._graphs)

    async def channel_history(self, gid, name, *, limit=None, recorded=False):
        return []

    async def node_call(self, name, args=None, **_where):
        self.calls.append((name, args))

    async def get_graph(self, gid):
        for g in self._graphs:
            if g.graph_id == gid:
                return g
        return None

    async def list_channels(self, gid):
        return tuple(self._channels_by_graph.get(gid, ()))

    async def creature_status(self, cid):
        self.calls.append(("creature_status", cid))
        for c in self._creatures:
            if c.creature_id == cid:
                return {"running": c.is_running}
        return None

    async def status_snapshot(self):
        return {"node": self.node_id}

    async def add_creature(self, *args, **kwargs):
        self.calls.append(("add_creature", args, kwargs))
        if self._add_creature_response is not None:
            return self._add_creature_response
        return CreatureInfo(
            creature_id="new-cid",
            name="new",
            graph_id="g",
            is_running=True,
            is_privileged=False,
            parent_creature_id=None,
            listen_channels=(),
            send_channels=(),
        )

    async def remove_creature(self, cid, *, subtree=False):
        self.calls.append(("remove_creature", cid, subtree))

    async def set_spawn_budget(self, cid, **limits):
        self.calls.append(("set_spawn_budget", cid, limits))

    async def update_channel(self, graph_id, name, **changes):
        self.calls.append(("update_channel", graph_id, name, changes))

    async def start_creature(self, cid):
        self.calls.append(("start_creature", cid))

    async def stop_creature(self, cid):
        self.calls.append(("stop_creature", cid))

    async def add_channel(self, gid, name, description=""):
        self.calls.append(("add_channel", gid, name, description))
        return ChannelInfo(name=name, description=description)

    async def remove_channel(self, gid, name):
        from kohakuterrarium.terrarium.graph.topology import TopologyDelta

        self.calls.append(("remove_channel", gid, name))
        return TopologyDelta(kind="nothing")

    async def connect(self, sid, rid, *, channel=None, into=None):
        return ConnectionResult(channel=channel or "ch", delta_kind="nothing")

    async def disconnect(self, sid, rid, *, channel=None, heard_elsewhere=()):
        return DisconnectionResult(channels=[channel or "ch"])

    async def inject_input(self, cid, msg, *, source="chat"):
        self.calls.append(("inject_input", cid, msg, source))

    async def command_inventory(self, cid):
        self.calls.append(("command_inventory", cid))
        return {"commands": [], "skills": []}

    async def shutdown(self):
        self.calls.append(("shutdown",))


def _info(cid, name="x", graph_id="g") -> CreatureInfo:
    return CreatureInfo(
        creature_id=cid,
        name=name,
        graph_id=graph_id,
        is_running=True,
        is_privileged=False,
        parent_creature_id=None,
        listen_channels=(),
        send_channels=(),
    )


def _make_service(remote_specs=None) -> MultiNodeTerrariumService:
    """Construct a service without running the real __init__.

    It has no engine of its own: every test puts its creatures on worker nodes
    via ``remote_specs``.
    """
    svc = MultiNodeTerrariumService.__new__(MultiNodeTerrariumService)
    svc._host = None
    svc.local = None
    svc.mirror = None
    svc.names = NodeNames(svc)
    svc._id_claims = []
    svc._demux = None
    svc._remotes = {}
    svc.on_remote, svc.on_machines, svc.directory = [], [], None
    svc._home = {}
    svc._creature_name_cache = {}
    svc._unanswered = {}
    svc._disputed = set()
    svc._record = HostRecord()
    svc._retiring = {}
    svc._cluster_link_refs = {}
    svc._cross_subs = {}
    svc._cluster_links = set()
    svc._runtime_graph_meta_lookup = None
    svc._drive_routes = DriveRouteCache()
    svc.group = GroupHost(svc)
    svc.messages = MessagesToWorkers(svc._host, svc._remotes, svc._home_for)
    svc.team_sync = TeamSync(svc)
    for node_id, creatures in (remote_specs or {}).items():
        svc._remotes[node_id] = _FakeService(node_id=node_id, creatures=creatures)
    return svc


def _give_adapter(svc: MultiNodeTerrariumService, adapter) -> None:
    """Give ``svc`` an engine of this computer that carries a broadcast adapter."""
    svc.local = LocalTerrariumService(Terrarium())
    svc.local.engine._broadcast_adapter = adapter


# ── lifecycle ──────────────────────────────────────────────────


class TestLifecycle:

    async def test_add_creature_routes_enroll_to_on_node(self):
        svc = _make_service(remote_specs={"w1": []})
        await svc.add_creature(None, on_node="w1", enroll=True)
        worker = svc.service_for("w1")
        assert worker.calls[-1][2]["enroll"] is True

        await svc.add_creature(None, on_node="w1")
        assert worker.calls[-1][2]["enroll"] is False

    async def test_no_creature_here_without_an_engine(self):
        svc = _make_service()
        with pytest.raises(KeyError):
            await svc.add_creature(None)

    async def test_shutdown_leaves_the_workers_alone(self):
        # Workers end with the process they run in.
        svc = _make_service(remote_specs={"w1": []})
        await svc.shutdown()
        assert ("shutdown",) not in svc._remotes["w1"].calls


# ── connect / disconnect ──────────────────────────────────────


class TestConnect:

    async def test_an_unknown_end_raises(self):
        svc = _make_service(remote_specs={"w1": [_info("a")]})
        for ends in (("ghost", "a"), ("a", "ghost")):
            with pytest.raises(KeyError):
                await svc.connect(*ends)


# ── per-creature routes (smoke) ───────────────────────────────


_OF_A_CREATURE = {
    "interrupt": {"send_now": True, "by_user": False},
    "list_jobs": {},
    "stop_job": {"job_id": "j"},
    "promote_job": {"job_id": "j"},
    "job_output": {"job_id": "j", "after": 5},
    "chat_history": {},
    "chat_branches": {},
    "regenerate": {"turn_index": 2, "branch_view": {1: 2}, "on_busy": "clear"},
    "edit_message": {"msg_idx": 1, "content": "x", "turn_index": 2, "on_busy": "clear"},
    "rewind": {"msg_idx": 4},
    "get_scratchpad": {},
    "patch_scratchpad": {"updates": {"k": None}},
    "list_triggers": {},
    "get_env": {},
    "get_system_prompt": {},
    "get_working_dir": {},
    "set_working_dir": {"new_path": "/new"},
    "workspace_changes": {"root": "/r"},
    "workspace_diff": {"path": "a", "old_path": "b", "root": "/r", "context": 1},
    "native_tool_inventory": {},
    "get_native_tool_options": {},
    "set_native_tool_options": {"tool": "t", "values": {"k": 1}},
    "switch_model": {"model": "m"},
    "list_plugins": {},
    "toggle_plugin": {"plugin_name": "p", "enabled": True, "by_hand": False},
    "seat_guest": {"guest_id": "g", "name": "claude", "privileged": True},
    "guest_request": {"verb": "who", "body": {"a": 1}},
    "list_pearls": {"branch_view": {1: 2}},
    "read_pearl_version": {"pearl_id": "p", "version_id": "v"},
    "read_pearl_content": {"pearl_id": "p", "version_id": "v"},
    "restore_pearl": {"pearl_id": "p", "version_id": "v"},
    "save_pearl": {"pearl_id": "p", "based_on": "v", "content": "x", "title": None},
    "report_page_errors": {"pearl_id": "p", "version_id": "v", "errors": [1]},
    "make_pearl": {"kind": "doc", "title": "T", "content": "x", "artifact": None},
}


@pytest.mark.parametrize("verb", _OF_A_CREATURE)
async def test_a_creature_is_asked_on_its_machine(verb):
    """The machine gets every argument, under the name it has there."""
    svc = _make_service(remote_specs={"w1": [_info("c1")], "w2": [_info("c2")]})
    takes, asked = inspect.signature(getattr(LocalTerrariumService, verb)), []

    async def answer(*args, **kwargs):
        asked.append(takes.bind(None, *args, **kwargs).arguments)
        return {"answer": verb}

    setattr(svc._remotes["w1"], verb, answer)
    given = _OF_A_CREATURE[verb]
    found = await getattr(svc, verb)("c1", **given)
    assert found == (None if verb in ("interrupt", "rewind") else {"answer": verb})
    ((creature, got),) = [(one["creature_id"], one) for one in asked]
    assert creature == "c1" and {name: got[name] for name in given} == given
