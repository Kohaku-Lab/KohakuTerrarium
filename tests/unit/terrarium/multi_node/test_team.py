"""Unit tests for :mod:`kohakuterrarium.terrarium.multi_node.team`."""

import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.plugins.permgate import remembered
from kohakuterrarium.core.memory.model import USER, NoteChange
from kohakuterrarium.core.memory.team.board import TeamBoard
from kohakuterrarium.terrarium.multi_node.team import TeamSync


class _Service:
    """Workers with one graph each, ``g-<worker>``, linked in a row."""

    def __init__(self, *workers):
        self.boards = {worker: TeamBoard() for worker in workers}
        self.allowed = {worker: {} for worker in workers}
        self.calls, self.broken, self._remotes = [], set(), list(workers)
        ends = [(worker, f"g-{worker}") for worker in workers]
        self._cluster_links = {frozenset(pair) for pair in zip(ends, ends[1:])}
        self.gate, self.odd = None, {}

    def service_for(self, worker):
        async def node_call(name, args):
            self.calls.append((worker, name))
            if self.gate is not None:
                await self.gate.wait()
            if worker in self.broken:
                raise LookupError(f"no operation {name}")
            assert args["graph_id"] == f"g-{worker}"
            board, allowed = self.boards[worker], self.allowed[worker]
            if name == "approvals.team_read":
                return remembered.decisions(allowed)
            if name == "approvals.team_join":
                return remembered.join(allowed, args["parts"])
            if name in ("rooms.team_read", "rooms.attention_read"):
                return {}
            if name == "memory.team_read":
                return self.odd.get(worker, board.rows())
            return board.join(args["rows"])

        return SimpleNamespace(node_call=node_call)

    def write(self, worker, name, text, at=1.0):
        change_id = f"team:{worker}{at}:{name}"
        self.boards[worker].put(
            NoteChange(name=name, text=text, by=USER, where="team", at=at, id=change_id)
        )

    def texts(self, worker):
        return {n: c.text for n, c in self.boards[worker].current().items()}


@pytest.fixture
def three():
    service = _Service("w1", "w2", "w3")
    service.write("w1", "api", "A", 1.0)
    service.write("w2", "api", "B", 2.0)
    service.write("w3", "api", "C", 3.0)
    return service


async def test_every_part_has_every_note(three):
    sync = TeamSync(three)
    await sync.sync("g-w2")
    assert three.texts("w1") == three.texts("w2") == three.texts("w3")
    assert sorted(three.texts("w1").values()) == ["A", "B", "C"]
    three.calls.clear()
    await sync.sync("g-w1")
    asked = {name for _, name in three.calls}
    assert asked == {
        "memory.team_read",
        "approvals.team_read",
        "rooms.team_read",
        "rooms.attention_read",
        "team.mcp_read",
    }, "nothing to send"


async def test_what_is_always_allowed_counts_on_every_machine_until_taken_back(three):
    sync, allowed = TeamSync(three), three.allowed
    remembered.allow(allowed["w1"], "bash")
    allowed["w2"]["plugin:permgate:allowed"] = ["write"]  # kept by an older session
    await sync.sync("g-w1")
    for state in allowed.values():
        assert remembered.allowed_tools(state) == ["bash", "write"]
    remembered.take_back(allowed["w3"], "bash")
    remembered.take_back(allowed["w3"], "write")
    await sync.sync("g-w1")
    assert not any(map(remembered.allowed_tools, allowed.values()))
    remembered.allow(allowed["w2"], "bash")
    await sync.sync("g-w3")
    assert remembered.allowed_tools(allowed["w1"]) == ["bash"]


async def test_one_that_is_away_or_too_old_does_not_stop_the_others(three):
    three.broken = {"w2"}
    await TeamSync(three).sync("g-w1")
    assert three.texts("w1") == three.texts("w3") == {"api": "A", "api-2": "C"}
    assert three.texts("w2") == {"api": "B"}
    three.broken, three._remotes = set(), ["w1", "w2"]
    three.calls.clear()
    await TeamSync(three).sync("g-w1")
    assert {worker for worker, _ in three.calls} == {"w1", "w2"}
    assert len(three.texts("w2")) == 3


@pytest.mark.parametrize("odd", [None, {"notes": 1}, [None, 7, {"text": "x"}]])
async def test_an_answer_that_makes_no_sense_does_not_stop_the_others(three, odd):
    three.odd["w2"] = odd
    await TeamSync(three).sync("g-w1")
    assert three.texts("w1") == three.texts("w3") == {"api": "A", "api-2": "C"}


async def test_changes_during_a_run_are_one_more_run(three):
    three.gate = asyncio.Event()
    sync = TeamSync(three)
    for _ in range(5):
        sync.wake("g-w1")
        await asyncio.sleep(0)
    three.write("w1", "late", "L", 4.0)
    three.gate.set()
    while sync._running:
        await asyncio.sleep(0)
    reads = [worker for worker, name in three.calls if name == "memory.team_read"]
    assert len(reads) == 6 and three.texts("w3")["late"] == "L"


async def test_a_graph_on_one_machine_asks_nobody():
    service = _Service("w1")
    sync = TeamSync(service)
    sync.wake("g-w1")
    sync.wake_node("w1")
    assert not sync._tasks


async def test_a_worker_that_answers_again_is_asked(three):
    sync = TeamSync(three)
    sync.wake_node("w3")
    while sync._running:
        await asyncio.sleep(0)
    assert len(three.texts("w1")) == 3
    sync.wake("g-w1")
    await sync.close()
    assert not sync._running
