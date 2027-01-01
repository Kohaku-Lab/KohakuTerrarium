"""Compact summary of the events an agent has recorded, folded in sequence order.

The digest holds what branch selection and checkpoint matching need from old
events (which turn/branch pairs exist, their lineage, their user messages,
where they sit in the log) so those events need not be read again.
"""

from typing import Any

from kohakuterrarium.session.store.events.carried import is_carried
from kohakuterrarium.session.store.events.former_names import current_type
from kohakuterrarium.session.store.events.lineage import ROOT, LineageTree
from kohakuterrarium.session.store.events.tally import TurnTally

VERSION = 9
MARK_EVERY = 256
CHUNK_ROWS = 1024
STUB_TYPE = "digest_stub"
STUB_FLAG = "_digest_stub"
# Id of the last event a stand-in for a whole turn and branch stands for.
STUB_LAST = "_digest_last"
USER_TYPES = ("user_message", "user_input")
JOINED_TYPE = "user_input_injected"
# Diagnostics that no view of the conversation reads.
TIMING_TYPE = "plugin_hook_timing"
CALL_TYPES = ("tool_call", "subagent_call")
RESULT_TYPES = ("tool_result", "subagent_result", "background_result")
COMPACT_TYPES = ("compact_replace", "compact_complete")
PEARL_TYPE = "pearl_version"
CHILD_TYPES = ("subagent_call", "subagent_token_usage", "subagent_result")
MEMORY_TYPES = ("memory_changed", "memory_seen")
# Messages from a place in a turn onward were taken out of the conversation.
REWOUND_EVENT = "context_rewound"
ANSWER_TYPE = "processing_complete"
APP_RENDERER = "kt.app"
QUESTION_KINDS = frozenset({"ask_text", "confirm", "selection", "card"})
QUESTION_RENDERERS = frozenset(f"kt.{kind}" for kind in QUESTION_KINDS)


def job_of(event: dict[str, Any]) -> str:
    """The job a recorded event is about; empty for one that is about none.

    A call of a tool names it ``call_id``, everything else ``job_id``. The metadata of
    a message names its job the same way.
    """
    return str(event.get("call_id") or event.get("job_id") or "")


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


class EventDigest(LineageTree):
    """Everything folded from one agent's events with a sequence below ``seq``."""

    def __init__(self) -> None:
        super().__init__()
        self.seq = 0
        self.count = 0
        self.max_id = 0
        # False once ids stop rising with the sequence or an id is missing.
        self.regular = True
        # Sequences of the recorded rows that could not be read into the digest.
        self.lost: list[int] = []
        self.first: list[int] | None = None
        self.last: list[int] | None = None
        # (sequence bound, largest event id below that bound), ascending.
        self.marks: list[list[int]] = []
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
        # [seq, turn, branch, message id] per channel message answered in the own chat.
        self.answers: list[list[Any]] = []
        # [seq] of every event that says what a sub-agent used.
        self.children: list[list[int]] = []
        # [seq, type] of every event outside the numbered turns, diagnostics left out.
        self.loose: list[list[Any]] = []
        # [seq, event id, turn, branch, lineage node] of what the user said into a
        # running turn.
        self.joined: list[list[int]] = []
        # [seq] of every event that took messages out of the conversation.
        self.rewinds: list[list[int]] = []
        # App widget id -> sequence of its newest recorded state, 0 without one.
        self.apps: dict[str, int] = {}
        # Question id -> sequence of its row, while its end is not recorded.
        self.questions: dict[str, int] = {}
        # Open question id -> the turn and branch of each of its rows.
        self.question_places: dict[str, list[list[int]]] = {}
        # What the turns did, and where their token usage is.
        self.tally = TurnTally()
        self.dirty_pairs: set[int] = set()
        self._pair_order: dict[tuple[int, int], int] = {}
        # The recorded path met last, and its node.
        self._path: Any = []
        self._path_node = ROOT

    @property
    def complete(self) -> bool:
        """Whether every recorded row below ``seq`` is in the digest."""
        return not self.lost

    def lose(self, seqs: list[int]) -> None:
        """Note the rows at ``seqs``, which cannot be read, as passed."""
        if seqs:
            self.lost.extend(seqs)
            self.regular = False
            self.seq = max(self.seq, max(seqs) + 1)

    def _shared_path(self, node: int, known: dict[int, list]) -> list[list[int]]:
        """The path of ``node`` as lists, extending the ancestors' paths in ``known``."""
        chain = []
        while node != ROOT and node not in known:
            chain.append(node)
            node = self.nodes[node][0]
        path = known[node] if node != ROOT else []
        for step in reversed(chain):
            path = known[step] = [*path, self.nodes[step][1:]]
        return path

    def _lineage(self, event: dict, turn: int) -> int:
        raw = event.get("parent_branch_path")
        if isinstance(raw, (list, tuple)):
            # A path is nearly always the one before it with a new end.
            known = len(self._path)
            goes_on = known > 0 and raw[:known] == self._path
            explicit = _pairs(raw[known:] if goes_on else raw)
            if goes_on or explicit:
                start = self._path_node if goes_on else ROOT
                self._path, self._path_node = raw[:], self.node_for(explicit, start)
                return self._path_node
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
        self.tally.fold(seq, event)
        kind = current_type(event.get("type"))
        if kind in COMPACT_TYPES:
            self.compacts.append([seq, eid if type(eid) is int else 0])
        if kind in MEMORY_TYPES:
            self.notes.append([seq])
        if kind in CHILD_TYPES:
            self.children.append([seq])
        if kind == REWOUND_EVENT:
            self.rewinds.append([seq])
        self._fold_pearl(seq, kind, event)
        self._fold_question(seq, kind, event)
        turn, branch = event.get("turn_index"), event.get("branch_id")
        paired = isinstance(turn, int) and isinstance(branch, int)
        if (not paired or turn <= 0 or branch <= 0) and kind != TIMING_TYPE:
            self.loose.append([seq, str(kind)])
        if kind == ANSWER_TYPE:
            where = [turn, branch] if paired else [None, None]
            ids = event.get("answered") or ()
            self.answers.extend([seq, *where, str(one)] for one in ids)
        if kind in CALL_TYPES or kind in RESULT_TYPES:
            job = job_of(event)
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
        if kind == JOINED_TYPE and type(eid) is int:
            node = self._lineage(event, turn) if node is None else node
            self.joined.append([seq, eid, turn, branch, node])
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

    def _fold_question(self, seq: int, kind: Any, event: dict) -> None:
        """Note a question that waits for the user, or its end.

        Sessions from before 2.2.0 have a row of the question's own kind and
        ``ui_supersede`` as its end.
        """
        match kind:
            case "widget":
                asks = event.get("asks") or event.get("renderer") in QUESTION_RENDERERS
                question_id = event.get("widget_id")
            case kind if kind in QUESTION_KINDS:
                asks, question_id = True, event.get("ui_event_id")
            case "widget_close" | "widget_message":
                self._end_question(event.get("widget_id"))
                return
            case "ui_supersede":
                self._end_question(event.get("ui_event_id"))
                return
            case _:
                return
        if not (asks and question_id and event.get("interactive")):
            return
        key, place = str(question_id), [event.get("turn_index"), event.get("branch_id")]
        if not is_carried(event):
            self.questions[key] = seq
            self.question_places.setdefault(key, [])
        if key in self.question_places and all(type(n) is int for n in place):
            if place not in self.question_places[key]:
                self.question_places[key].append(place)

    def _end_question(self, question_id: Any) -> None:
        self.questions.pop(str(question_id), None)
        self.question_places.pop(str(question_id), None)

    def pearl_seqs(self) -> list[int]:
        """Sequences of every event the pearls are read from, ascending."""
        states = {seq for seq in self.apps.values() if seq}
        return sorted({seq for seq, _ in self.pearls} | states)

    def memory_seqs(self) -> list[int]:
        """Sequences of every event the notes are read from, ascending."""
        return [seq for (seq,) in self.notes]

    def answered_messages(self, branch_view: dict[int, int] | None) -> set[str]:
        """Channel messages answered in the own chat on the branches of the view."""
        selected = self.select(branch_view)
        return {
            message_id
            for _, turn, branch, message_id in self.answers
            if turn is None or selected.get(turn) == branch
        }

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

    def late_results(self, seq: int) -> tuple[list[int], set[str]]:
        """Results from ``seq`` on whose call came before it, and their jobs."""
        rows = [
            (at, job)
            for at, is_result, job, *_ in self.jobs
            if is_result and at >= seq and self.calls.get(job, seq) < seq
        ]
        return [at for at, _ in rows], {job for _, job in rows}

    def summaries_below(self, floor: int | None = None) -> list[int]:
        """Sequences of the compaction summaries, below ``floor`` when given."""
        return [seq for seq, _ in self.compacts if floor is None or seq < floor]

    def seq_floor(self, event_id: int) -> int:
        """A sequence below which every folded event has an id of at most ``event_id``."""
        return self.floor_mark(event_id)[0]

    def floor_mark(self, event_id: int) -> tuple[int, int]:
        """``seq_floor`` with the largest event id below it."""
        low, high = 0, len(self.marks)
        while low < high:
            mid = (low + high) // 2
            if self.marks[mid][1] <= event_id:
                low = mid + 1
            else:
                high = mid
        seq, max_id = self.marks[low - 1] if low else (0, 0)
        return seq, max_id

    def select(self, branch_view: dict[int, int] | None) -> dict[int, int]:
        """The live branch of every turn, as replay selection resolves it."""
        pairs = ((*pair, entry[2]) for pair, entry in self.pairs.items())
        return self.select_branches(pairs, branch_view)

    def live_user_turns(self, branch_view: dict[int, int] | None) -> list[int]:
        """The turns whose user message is live under ``branch_view``, ascending."""
        selected = self.select(branch_view)
        leaves = self.leaving_turns(selected)
        return sorted(
            {
                turn
                for _, _, kind, turn, branch, node in self.users
                if kind == "user_message"
                and selected.get(turn) == branch
                and (node == ROOT or leaves[node] >= turn)
            }
        )

    def stubs(
        self, below_seq: int, selected: dict[int, int], below_id: int | None = None
    ) -> list[tuple[int, dict]]:
        """``(seq, stand-in)`` for the folded events below ``below_seq``.

        One per turn/branch pair plus one per user message, in sequence order,
        carrying type, id, turn, branch and a one-step lineage: a selected pair
        names the selected pair before it, any other pair names a branch that
        ``selected`` cannot contain, so replay selection resolves to ``selected``.
        ``below_id`` is the largest id that is stood in for, when that ends earlier.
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
                    STUB_LAST: (
                        entry[5]
                        if below_id is None
                        else max(entry[1], min(entry[5], below_id))
                    ),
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
            "lost": list(self.lost),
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
            "answers": len(self.answers),
            "children": len(self.children),
            "loose": len(self.loose),
            "rewinds": len(self.rewinds),
            "joined": len(self.joined),
            "turns": len(self.tally.turns),
            "usage": len(self.tally.usage),
            "calls": self.tally.calls,
            "apps": dict(self.apps),
            "questions": dict(self.questions),
            "question_places": {
                key: [list(place) for place in places]
                for key, places in self.question_places.items()
            },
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
        answers: list,
        children: list,
        loose: list,
        rewinds: list,
        joined: list,
        turns: list,
        usage: list,
    ) -> "EventDigest":
        """Rebuild a digest from its persisted head record and row tables."""
        digest = cls()
        digest.seq = header["seq"]
        digest.count = header["count"]
        digest.max_id = header["max_id"]
        digest.regular = bool(header["regular"])
        digest.lost = list(header.get("lost") or ())
        digest.first = header["first"]
        digest.last = header["last"]
        digest.marks = [list(row) for row in marks]
        digest.add_nodes(nodes)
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
        digest.answers = [list(row) for row in answers]
        digest.children = [list(row) for row in children]
        digest.loose = [list(row) for row in loose]
        digest.rewinds = [list(row) for row in rewinds]
        digest.joined = [list(row) for row in joined]
        digest.tally = TurnTally.restore(header["calls"], turns, usage)
        digest.apps = dict(header["apps"])
        digest.questions = dict(header["questions"])
        places = header.get("question_places") or {}
        digest.question_places = {key: list(found) for key, found in places.items()}
        return digest
