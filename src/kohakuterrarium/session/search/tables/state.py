"""Persisted record of what the history index covers and on which branches."""

from collections.abc import Iterable, Iterator
from typing import Any

from kohakuterrarium.session.history.branch_paths import _coerce_path, added_pairs
from kohakuterrarium.session.store.events.lineage import ROOT, LineageTree

INDEX_VERSION = 1
HEAD_KEY = "index:head"
CHUNK_ROWS = 512
# Owner of a group whose agent is indexed again from its first event.
RETIRED = -1
# Owner of a retired group that has no rows left in the keyword table.
SWEPT = -2

# (turn, branch, lineage node); events without coordinates share NO_BRANCH.
Coordinates = tuple[int | None, int | None, int]
NO_BRANCH: Coordinates = (None, None, ROOT)


def _new_cursor() -> dict[str, Any]:
    return {
        "count": 0,
        "anchor": "",
        "round": 0,
        "block": 0,
        "rows": 0,
        "nodes": 0,
        "sourced": True,
    }


class AgentLineage(LineageTree):
    """The branch coordinates one agent's indexed events were recorded under.

    Events with equal coordinates form a *group*: they are all live or all
    left out under any branch view, so an index row stores its group number.
    """

    def __init__(self) -> None:
        super().__init__()
        self.groups: dict[Coordinates, int] = {}
        # (turn, branch) -> the node it was first recorded under.
        self.pairs: dict[tuple[int, int], int] = {}
        self._maxima: dict[int, int] = {}
        # turn -> node of the lineage an event without a path inherits.
        self._inherited: dict[int, int] = {}
        self._path: Any = None
        self._path_node = ROOT

    def coordinates(self, event: dict) -> Coordinates:
        """The coordinates of the next event in recorded order."""
        turn, branch = event.get("turn_index"), event.get("branch_id")
        if not isinstance(turn, int) or not isinstance(branch, int):
            return NO_BRANCH
        raw = event.get("parent_branch_path")
        if raw and raw is self._path:
            return turn, branch, self._path_node
        added = added_pairs(raw, self._path) if self._path else None
        if added is not None:
            self._path, self._path_node = raw, self.node_for(added, self._path_node)
            return turn, branch, self._path_node
        path = _coerce_path(raw)
        if not path:
            return turn, branch, self._inherited_node(turn)
        self._path, self._path_node = raw, self.node_for(path)
        return turn, branch, self._path_node

    def _inherited_node(self, turn: int) -> int:
        node = self._inherited.get(turn)
        if node is None:
            node = self.node_for(sorted(p for p in self._maxima.items() if p[0] < turn))
            self._inherited[turn] = node
        return node

    def add_group(self, coordinates: Coordinates, number: int) -> None:
        """Register a group under the number its index rows carry."""
        self.groups[coordinates] = number
        turn, branch, node = coordinates
        if turn is None:
            return
        self.pairs.setdefault((turn, branch), node)
        if branch > self._maxima.get(turn, 0):
            self._maxima[turn] = branch
            self._inherited = {t: n for t, n in self._inherited.items() if t <= turn}

    def select(self, view: dict[int, int] | None) -> dict[int, int]:
        """The live branch of every indexed turn under a branch view."""
        return self.select_branches(
            ((*pair, node) for pair, node in self.pairs.items()), view
        )

    def live_groups(self, view: dict[int, int] | None) -> Iterator[int]:
        """Numbers of the groups that are live under a branch view."""
        selected = self.select(view)
        leaves = self.leaving_turns(selected)
        for (turn, branch, node), number in self.groups.items():
            if turn is None or (
                selected.get(turn) == branch and (node == ROOT or leaves[node] >= turn)
            ):
                yield number


class IndexState:
    """Names, groups and cursors of the index, written together per commit.

    Changes stay in memory until :meth:`commit`. After a failed operation
    :meth:`invalidate` drops them, so the next :meth:`refresh` reads the last
    committed record. All methods block on the owning vault.
    """

    def __init__(self, table: Any) -> None:
        self._table = table
        self.invalidate()

    def invalidate(self) -> None:
        """Forget everything not committed."""
        self.head: dict[str, Any] = {}
        # The revision of the committed record that ``head`` is, None for one begun here.
        self._committed: int | None = None
        # [agent number, turn, branch, node] per group.
        self.groups: list[list[Any]] = []
        self._lineages: dict[int, AgentLineage] = {}
        self._cursors: dict[int, dict[str, Any]] = {}
        self._dirty_groups: set[int] = set()
        self._dirty_agents: set[int] = set()

    def refresh(self) -> bool:
        """Read the committed record; False when none of this version exists."""
        stored = self._table.get(HEAD_KEY)
        if not isinstance(stored, dict) or stored.get("version") != INDEX_VERSION:
            self.invalidate()
            return False
        if self._committed == stored["revision"]:
            return True
        self.invalidate()
        self.head = stored
        self.groups = list(self._read_chunks("index:groups", stored["groups"]))
        self._committed = stored["revision"]
        return True

    def begin(self) -> None:
        """Start an empty record; it is stored by the first commit.

        Until then a record that another handle committed meanwhile goes before it.
        """
        self.invalidate()
        former = self._table.get(HEAD_KEY)
        self.head = {
            "version": INDEX_VERSION,
            # Counts on from a replaced record, so every reader notices.
            "revision": former["revision"] if isinstance(former, dict) else 0,
            # Changes only when the whole index is replaced.
            "epoch": former.get("epoch", 0) + 1 if isinstance(former, dict) else 1,
            # Largest row id that belongs to a committed batch.
            "rows_end": 0,
            "rows": 0,
            "max_round": 0,
            "agents": [],
            # The first name is that of rows without a tool.
            "tools": [""],
            "groups": 0,
            # Row id from which rows of retired groups may still be stored, or 0.
            "sweep_from": 0,
        }

    def _read_chunks(self, name: str, count: int) -> Iterator[Any]:
        for start in range(0, count, CHUNK_ROWS):
            rows = self._table[f"{name}:{start // CHUNK_ROWS}"]
            yield from rows[: count - start]

    @staticmethod
    def _number(names: list[str], name: str) -> int:
        try:
            return names.index(name)
        except ValueError:
            names.append(name)
            return len(names) - 1

    def agent_number(self, name: str) -> int:
        """The number of an agent, assigned on first use."""
        known = len(self.head["agents"])
        number = self._number(self.head["agents"], name)
        if number == known:
            # A replaced record may have left a cursor under this number.
            self._start_over(number)
        return number

    def tool_number(self, name: str) -> int:
        """The number of a tool name, assigned on first use."""
        return self._number(self.head["tools"], name)

    def known_agent(self, name: str) -> int | None:
        """The number of an agent that has been indexed, or None."""
        names = self.head.get("agents", [])
        return names.index(name) if name in names else None

    def cursor(self, agent: int) -> dict[str, Any]:
        """How far an agent's events are indexed; changes need :meth:`commit`."""
        if agent not in self._cursors:
            stored = self._table.get(f"index:agent:{agent}")
            self._cursors[agent] = dict(stored) if stored else _new_cursor()
        return self._cursors[agent]

    def lineage(self, agent: int) -> AgentLineage:
        """The branch coordinates known for an agent."""
        lineage = self._lineages.get(agent)
        if lineage is None:
            lineage = self._lineages[agent] = AgentLineage()
            nodes = self.cursor(agent)["nodes"]
            lineage.add_nodes(self._read_chunks(f"index:nodes:{agent}", nodes))
            for number, (owner, *coordinates) in enumerate(self.groups):
                if owner == agent:
                    lineage.add_group(tuple(coordinates), number)
        return lineage

    def group_of(self, agent: int, event: dict) -> int:
        """The group number of the next event of an agent, in recorded order."""
        lineage = self.lineage(agent)
        coordinates = lineage.coordinates(event)
        number = lineage.groups.get(coordinates)
        if number is None:
            number = len(self.groups)
            self.groups.append([agent, *coordinates])
            self._dirty_groups.add(number // CHUNK_ROWS)
            lineage.add_group(coordinates, number)
        return number

    def retire(self, agent: int) -> None:
        """Leave out everything indexed for an agent and start it over."""
        self.head["rows"] -= self.cursor(agent)["rows"]
        self.head["sweep_from"] = 1
        for number, row in enumerate(self.groups):
            if row[0] == agent:
                row[0] = RETIRED
                self._dirty_groups.add(number // CHUNK_ROWS)
        self._start_over(agent)

    def _start_over(self, agent: int) -> None:
        self._cursors[agent] = _new_cursor()
        self._lineages[agent] = AgentLineage()
        self._dirty_agents.add(agent)

    def finish_sweep(self) -> None:
        """Record that no row of a retired group is stored any more."""
        self.head["sweep_from"] = 0
        for number, row in enumerate(self.groups):
            if row[0] == RETIRED:
                row[0] = SWEPT
                self._dirty_groups.add(number // CHUNK_ROWS)

    def touch(self, agent: int) -> None:
        """Include an agent's cursor and lineage in the next commit."""
        self._dirty_agents.add(agent)

    def commit(self) -> None:
        """Store every change since the last commit in one transaction."""
        self.head["revision"] += 1
        self.head["groups"] = len(self.groups)
        rows: list[tuple[str, Any]] = []
        for chunk in self._dirty_groups:
            rows.append((f"index:groups:{chunk}", _chunk(self.groups, chunk)))
        for agent in self._dirty_agents:
            cursor, nodes = self.cursor(agent), self.lineage(agent).nodes
            for chunk in range(
                cursor["nodes"] // CHUNK_ROWS, -(-len(nodes) // CHUNK_ROWS)
            ):
                rows.append((f"index:nodes:{agent}:{chunk}", _chunk(nodes, chunk)))
            cursor["nodes"] = len(nodes)
            rows.append((f"index:agent:{agent}", dict(cursor)))
        rows.append((HEAD_KEY, dict(self.head)))
        self._table.put_many(rows)
        self._committed = self.head["revision"]
        self._dirty_groups.clear()
        self._dirty_agents.clear()

    def live_groups(
        self, agents: Iterable[tuple[int, dict[int, int] | None]]
    ) -> set[int]:
        """Groups that are live for ``(agent number, branch view)`` pairs."""
        live: set[int] = set()
        for agent, view in agents:
            live.update(self.lineage(agent).live_groups(view))
        return live


def _chunk(rows: list, number: int) -> list:
    return rows[number * CHUNK_ROWS : (number + 1) * CHUNK_ROWS]
