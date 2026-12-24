"""Tree of recorded branch paths and the branch selection resolved over it."""

import math
from collections.abc import Iterable

ROOT = -1


class LineageTree:
    """Every parent path of one agent's events as nodes of a shared tree.

    A node is one ``(turn, branch)`` step below its parent node; ``ROOT`` is
    the empty path. Paths that share a beginning share its nodes.
    """

    def __init__(self) -> None:
        # node -> [parent node, turn, branch].
        self.nodes: list[list[int]] = []
        self._children: dict[tuple[int, int, int], int] = {}

    def add_nodes(self, rows: Iterable[Iterable[int]]) -> None:
        """Append stored nodes in the order they were created."""
        for parent, turn, branch in rows:
            self._children[(parent, turn, branch)] = len(self.nodes)
            self.nodes.append([parent, turn, branch])

    def node_for(self, path: Iterable[tuple[int, int]], node: int = ROOT) -> int:
        """The lineage node of ``path`` below ``node``, created on first use."""
        for turn, branch in path:
            key = (node, turn, branch)
            found = self._children.get(key)
            if found is None:
                found = len(self.nodes)
                self.nodes.append([node, turn, branch])
                self._children[key] = found
            node = found
        return node

    def path_of(self, node: int) -> list[tuple[int, int]]:
        """The lineage a node stands for, oldest turn first."""
        out = []
        while node != ROOT:
            parent, turn, branch = self.nodes[node]
            out.append((turn, branch))
            node = parent
        out.reverse()
        return out

    def _matches(
        self, node: int, selected: dict[int, int], turn: int, memo: dict[int, bool]
    ) -> bool:
        chain = []
        verdict = True
        while node != ROOT:
            known = memo.get(node)
            if known is not None:
                verdict = known
                break
            chain.append(node)
            node = self.nodes[node][0]
        # A lineage naming only turns already resolved has a final verdict.
        settled = True
        for item in reversed(chain):
            _, path_turn, path_branch = self.nodes[item]
            if path_turn in selected and selected[path_turn] != path_branch:
                verdict = False
            if not path_turn < turn:
                settled = False
            if settled:
                memo[item] = verdict
        return verdict

    def select_branches(
        self,
        pairs: Iterable[tuple[int, int, int]],
        branch_view: dict[int, int] | None,
    ) -> dict[int, int]:
        """The live branch of every turn, as replay selection resolves it.

        ``pairs`` holds ``(turn, branch, node)`` once per recorded turn and
        branch, with the lineage the pair was first recorded under.
        """
        by_turn: dict[int, list[tuple[int, int]]] = {}
        for turn, branch, node in pairs:
            by_turn.setdefault(turn, []).append((node, branch))
        selected: dict[int, int] = {}
        override = dict(branch_view or {})
        memo: dict[int, bool] = {}
        for turn in sorted(by_turn):
            candidates = [
                branch
                for node, branch in by_turn[turn]
                if self._matches(node, selected, turn, memo)
            ]
            if not candidates:
                continue
            if turn in override and override[turn] in candidates:
                selected[turn] = next(b for b in candidates if b == override[turn])
                continue
            selected[turn] = max(candidates)
        return selected

    def leaving_turns(self, selected: dict[int, int]) -> list[float]:
        """Per node, the earliest turn at which its path leaves ``selected``."""
        leaves: list[float] = []
        for parent, turn, branch in self.nodes:
            conflict = selected.get(turn, branch) != branch
            own = turn if conflict else math.inf
            leaves.append(own if parent == ROOT else min(own, leaves[parent]))
        return leaves
