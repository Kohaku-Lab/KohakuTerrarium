"""Compact summary of the events an agent has recorded, folded in sequence order.

The digest holds what branch selection and checkpoint matching need from old
events (which turn/branch pairs exist, their lineage, their user messages,
where they sit in the log) so those events need not be read again.
"""

import math
from typing import Any

VERSION = 4
MARK_EVERY = 256
CHUNK_ROWS = 1024
STUB_TYPE = "digest_stub"
STUB_FLAG = "_digest_stub"
USER_TYPES = ("user_message", "user_input")
CALL_TYPES = ("tool_call", "subagent_call")
RESULT_TYPES = ("tool_result", "subagent_result", "background_result")
COMPACT_TYPES = ("compact_replace", "compact_complete")
PEARL_TYPE = "pearl_version"
NOTE_TYPES = ("note_changed", "note_seen")
APP_RENDERER = "kt.app"

ROOT = -1


def _pairs(raw: Any) -> list[tuple[int, int]]:
    """The integer pairs of a recorded ``parent_branch_path``."""
    if not raw:
        return []
    out = []
    try:
        for item in raw:
            if isinstance(item, (list, tuple)) and len(item) == 2:
                turn, branch = item
                if isinstance(turn, int) and isinstance(branch, int):
                    out.append((turn, branch))
    except TypeError:
        return []
    return out


class EventDigest:
    """Everything folded from one agent's events with a sequence below ``seq``."""

    def __init__(self) -> None:
        self.seq = 0
        self.count = 0
        self.max_id = 0
        # False once ids stop rising with the sequence or an id is missing.
        self.regular = True
        # False once a recorded row could not be read into the digest.
        self.complete = True
        self.first: list[int] | None = None
        self.last: list[int] | None = None
        # (sequence bound, largest event id below that bound), ascending.
        self.marks: list[list[int]] = []
        # Lineage tree: node -> (parent node, turn, branch).
        self.nodes: list[list[int]] = []
        self._children: dict[tuple[int, int, int], int] = {}
        # (turn, branch) -> [first seq, first event id, node, low seq, high seq].
        self.pairs: dict[tuple[int, int], list[int]] = {}
        # [seq, event id, type, turn, branch, node] per user message, by sequence.
        self.users: list[list[Any]] = []
        self.maxima: dict[int, int] = {}
        # [seq, is_result, job, turn, branch, event id] per call and result.
        self.jobs: list[list[Any]] = []
        self.calls: dict[str, int] = {}
        # [seq, event id] of every compaction summary.
        self.compacts: list[list[int]] = []
        # [seq, app widget id or ""] of every event a pearl is read from.
        self.pearls: list[list[Any]] = []
        # [seq] of every event the notes are read from.
        self.notes: list[list[int]] = []
        # App widget id -> sequence of its newest recorded state, 0 without one.
        self.apps: dict[str, int] = {}
        self.dirty_pairs: set[int] = set()
        self._pair_order: dict[tuple[int, int], int] = {}

    def node_for(self, path: list[tuple[int, int]]) -> int:
        """The lineage node of ``path``, created on first use."""
        node = ROOT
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

    def _shared_path(self, node: int, known: dict[int, list]) -> list[list[int]]:
        """``path_of(node)`` as lists, extending the ancestors' paths in ``known``."""
        chain = []
        while node != ROOT and node not in known:
            chain.append(node)
            node = self.nodes[node][0]
        path = known[node] if node != ROOT else []
        for step in reversed(chain):
            path = known[step] = [*path, self.nodes[step][1:]]
        return path

    def _lineage(self, event: dict, turn: int) -> int:
        explicit = _pairs(event.get("parent_branch_path"))
        if explicit:
            return self.node_for(explicit)
        return self.node_for(sorted(p for p in self.maxima.items() if p[0] < turn))

    def fold(self, seq: int, event: Any) -> None:
        """Fold the event at ``seq``; events must arrive in rising sequence order."""
        self.seq = seq + 1
        self.count += 1
        if not isinstance(event, dict):
            self.regular = False
            return
        eid = event.get("event_id")
        if type(eid) is not int or eid <= self.max_id:
            self.regular = False
        if type(eid) is int:
            self.max_id = max(self.max_id, eid)
            if self.first is None:
                self.first = [seq, eid]
            self.last = [seq, eid]
        if self.count % MARK_EVERY == 0:
            self.marks.append([self.seq, self.max_id])
        kind = event.get("type")
        if kind in COMPACT_TYPES:
            self.compacts.append([seq, eid if type(eid) is int else 0])
        if kind in NOTE_TYPES:
            self.notes.append([seq])
        self._fold_pearl(seq, kind, event)
        turn, branch = event.get("turn_index"), event.get("branch_id")
        paired = isinstance(turn, int) and isinstance(branch, int)
        if kind in CALL_TYPES or kind in RESULT_TYPES:
            job = str(event.get("call_id") or event.get("job_id") or "")
            row = [seq, kind in RESULT_TYPES, job]
            where = [turn, branch] if paired else [None, None]
            self.jobs.append([*row, *where, eid if type(eid) is int else 0])
            if kind in CALL_TYPES and job:
                self.calls.setdefault(job, seq)
        if not paired:
            return
        pair = (turn, branch)
        entry = self.pairs.get(pair)
        node = None
        if entry is None:
            node = self._lineage(event, turn)
            self._pair_order[pair] = len(self.pairs)
            first = eid if type(eid) is int else 0
            self.pairs[pair] = [seq, first, node, seq, seq, first]
        else:
            entry[4] = seq
            if type(eid) is int:
                entry[5] = eid
        self.dirty_pairs.add(self._pair_order[pair])
        if kind in USER_TYPES:
            if node is None:
                node = self._lineage(event, turn)
            self.users.append(
                [seq, eid if type(eid) is int else 0, kind, turn, branch, node]
            )
        if branch > self.maxima.get(turn, 0):
            self.maxima[turn] = branch

    def _fold_pearl(self, seq: int, kind: Any, event: dict) -> None:
        """Note an event that makes, changes or carries the state of a pearl."""
        match kind:
            case "widget" if event.get("renderer") == APP_RENDERER:
                widget_id = str(event.get("widget_id") or "")
                self.apps.setdefault(widget_id, 0)
                self.pearls.append([seq, widget_id])
            case "widget_update" if event.get("widget_id") in self.apps:
                self.pearls.append([seq, event["widget_id"]])
            case "widget_state" if event.get("widget_id") in self.apps:
                self.apps[event["widget_id"]] = seq
            case "tool_result" if event.get("canvas_preview"):
                self.pearls.append([seq, ""])
            case kind if kind == PEARL_TYPE:
                self.pearls.append([seq, ""])

    def pearl_seqs(self) -> list[int]:
        """Sequences of every event the pearls are read from, ascending."""
        states = {seq for seq in self.apps.values() if seq}
        return sorted({seq for seq, _ in self.pearls} | states)

    def note_seqs(self) -> list[int]:
        """Sequences of every event the notes are read from, ascending."""
        return [seq for (seq,) in self.notes]

    def unreplaced_jobs(
        self, floor: int, replaced: set[tuple[int, int]] | None
    ) -> tuple[list[int], set[str]]:
        """Job events below ``floor`` that a summary over ``replaced`` pairs left standing.

        Returns their sequences and the job ids of the results among them. A
        summary without recorded pairs (``None``) replaces every paired event.
        """
        seqs, results = [], set()
        for seq, is_result, job, turn, branch, _ in self.jobs:
            if seq >= floor:
                break
            if turn is not None and (replaced is None or (turn, branch) in replaced):
                continue
            seqs.append(seq)
            if is_result and job:
                results.add(job)
        return seqs, results

    def replaced_range(
        self, path: set[tuple[int, int]], keep_count: int
    ) -> tuple[int, int] | None:
        """Event id range of ``path`` older than its last ``keep_count`` user turns.

        Only meaningful while :attr:`regular`: ids then rise with sequence, so
        each turn's first and last ids bound it.
        """
        if not path or not self.count:
            return None
        turns: list[int] = []
        seen: set[int] = set()
        for _, _, kind, turn, branch, _ in self.users:
            if kind == "user_message" and (turn, branch) in path and turn not in seen:
                seen.add(turn)
                turns.append(turn)
        if len(turns) <= keep_count:
            return None
        first_live = turns[-keep_count] if keep_count > 0 else None
        bounds = [
            (entry[1], entry[5])
            for (turn, branch), entry in self.pairs.items()
            if (turn, branch) in path and (first_live is None or turn < first_live)
        ]
        if not bounds:
            return None
        return min(low for low, _ in bounds), max(high for _, high in bounds)

    def job_seqs(
        self, jobs: set[str], result_ids: set[int]
    ) -> tuple[list[int], list[int]]:
        """Sequences of the calls of ``jobs``, and of their results or ``result_ids``."""
        calls, results = [], []
        for seq, is_result, job, _, _, eid in self.jobs:
            if is_result:
                if job in jobs or eid in result_ids:
                    results.append(seq)
            elif job in jobs:
                calls.append(seq)
        return calls, results

    def calls_below(self, floor: int, jobs: set[str]) -> list[int]:
        """Sequences below ``floor`` of the first call of each of ``jobs``."""
        found = (self.calls.get(job) for job in jobs)
        return sorted({seq for seq in found if seq is not None and seq < floor})

    def summaries_below(self, floor: int | None = None) -> list[int]:
        """Sequences of the compaction summaries, below ``floor`` when given."""
        return [seq for seq, _ in self.compacts if floor is None or seq < floor]

    def seq_floor(self, event_id: int) -> int:
        """A sequence below which every folded event has an id of at most ``event_id``."""
        low, high = 0, len(self.marks)
        while low < high:
            mid = (low + high) // 2
            if self.marks[mid][1] <= event_id:
                low = mid + 1
            else:
                high = mid
        return self.marks[low - 1][0] if low else 0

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

    def select(self, branch_view: dict[int, int] | None) -> dict[int, int]:
        """The live branch of every turn, as replay selection resolves it."""
        by_turn: dict[int, list[tuple[int, int]]] = {}
        for (turn, branch), entry in self.pairs.items():
            by_turn.setdefault(turn, []).append((entry[2], branch))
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

    def live_user_turns(self, branch_view: dict[int, int] | None) -> list[int]:
        """The turns whose user message is live under ``branch_view``, ascending."""
        selected = self.select(branch_view)
        # The earliest turn at which each lineage leaves the selection.
        leaves: list[float] = []
        for parent, turn, branch in self.nodes:
            conflict = selected.get(turn, branch) != branch
            own = turn if conflict else math.inf
            leaves.append(own if parent == ROOT else min(own, leaves[parent]))
        return sorted(
            {
                turn
                for _, _, kind, turn, branch, node in self.users
                if kind == "user_message"
                and selected.get(turn) == branch
                and (node == ROOT or leaves[node] >= turn)
            }
        )

    def stubs(self, below_seq: int, selected: dict[int, int]) -> list[tuple[int, dict]]:
        """``(seq, stand-in)`` for the folded events below ``below_seq``.

        One per turn/branch pair plus one per user message, in sequence order,
        carrying type, id, turn, branch and a one-step lineage: a selected pair
        names the selected pair before it, any other pair names a branch that
        ``selected`` cannot contain, so replay selection resolves to ``selected``.
        """
        turns = sorted(selected)
        before = {turn: turns[i - 1] for i, turn in enumerate(turns) if i}
        poison = [[turns[0], -1]] if turns else []

        def lineage(turn: int, branch: int) -> list[list[int]]:
            if selected.get(turn) != branch:
                return poison
            previous = before.get(turn)
            return [] if previous is None else [[previous, selected[previous]]]

        rows: dict[int, dict] = {}
        for (turn, branch), entry in self.pairs.items():
            if entry[0] < below_seq:
                rows[entry[0]] = {
                    "type": STUB_TYPE,
                    "event_id": entry[1],
                    "turn_index": turn,
                    "branch_id": branch,
                    "parent_branch_path": lineage(turn, branch),
                    STUB_FLAG: True,
                }
        for seq, eid, kind, turn, branch, _ in self.users:
            if seq < below_seq:
                rows[seq] = {
                    "type": kind,
                    "event_id": eid,
                    "turn_index": turn,
                    "branch_id": branch,
                    "parent_branch_path": lineage(turn, branch),
                    STUB_FLAG: True,
                }
        return sorted(rows.items())

    def selection_events(self) -> list[dict]:
        """Payload-free events that resolve a branch view as the whole log would.

        One per turn-and-branch at its first sequence, plus every user event
        with the lineage it was recorded under.
        """
        rows: dict[int, dict] = {}
        for (turn, branch), entry in self.pairs.items():
            rows[entry[0]] = {
                "type": STUB_TYPE,
                "event_id": entry[1],
                "turn_index": turn,
                "branch_id": branch,
                STUB_FLAG: True,
            }
        paths: dict[int, list[list[int]]] = {}
        for seq, eid, kind, turn, branch, node in self.users:
            rows[seq] = {
                "type": kind,
                "event_id": eid,
                "turn_index": turn,
                "branch_id": branch,
                "parent_branch_path": self._shared_path(node, paths),
                STUB_FLAG: True,
            }
        return [rows[seq] for seq in sorted(rows)]

    def header(self) -> dict:
        """The persisted head record; row tables are stored beside it in chunks."""
        return {
            "version": VERSION,
            "seq": self.seq,
            "count": self.count,
            "max_id": self.max_id,
            "regular": self.regular,
            "first": self.first,
            "last": self.last,
            "marks": len(self.marks),
            "nodes": len(self.nodes),
            "pairs": len(self.pairs),
            "users": len(self.users),
            "jobs": len(self.jobs),
            "compacts": len(self.compacts),
            "pearls": len(self.pearls),
            "notes": len(self.notes),
            "apps": dict(self.apps),
        }

    def pair_rows(self) -> list[list[int]]:
        """``[turn, branch, first seq, first id, node, low, high, last id]`` rows."""
        return [[turn, branch, *entry] for (turn, branch), entry in self.pairs.items()]

    @classmethod
    def restore(
        cls,
        header: dict,
        marks: list,
        nodes: list,
        pairs: list,
        users: list,
        jobs: list,
        compacts: list,
        pearls: list,
        notes: list,
    ) -> "EventDigest":
        """Rebuild a digest from its persisted head record and row tables."""
        digest = cls()
        digest.seq = header["seq"]
        digest.count = header["count"]
        digest.max_id = header["max_id"]
        digest.regular = bool(header["regular"])
        digest.first = header["first"]
        digest.last = header["last"]
        digest.marks = [list(row) for row in marks]
        for parent, turn, branch in nodes:
            digest._children[(parent, turn, branch)] = len(digest.nodes)
            digest.nodes.append([parent, turn, branch])
        for turn, branch, *entry in pairs:
            digest._pair_order[(turn, branch)] = len(digest.pairs)
            digest.pairs[(turn, branch)] = list(entry)
            if branch > digest.maxima.get(turn, 0):
                digest.maxima[turn] = branch
        digest.users = [list(row) for row in users]
        digest.jobs = [list(row) for row in jobs]
        for seq, is_result, job, _, _, _ in digest.jobs:
            if not is_result and job:
                digest.calls.setdefault(job, seq)
        digest.compacts = [list(row) for row in compacts]
        digest.pearls = [list(row) for row in pearls]
        digest.notes = [list(row) for row in notes]
        digest.apps = dict(header["apps"])
        return digest
