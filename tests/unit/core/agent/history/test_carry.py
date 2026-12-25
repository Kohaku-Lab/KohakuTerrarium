"""A new branch of a turn repeats what came before the answer it replaces."""

import pytest

from kohakuterrarium.builtins.kt_ui.inline_state import block_ids
from kohakuterrarium.core.agent.history.carry import carry_turn, last_answer_start
from kohakuterrarium.session.conversation.message_history import (
    replay_with_settled_tools,
)
from kohakuterrarium.session.pearls.read import list_pearls
from kohakuterrarium.session.store import SessionStore

UI = '<ui state="{n: 0}"><text>pick</text></ui>'


@pytest.fixture
def store(tmp_path):
    opened = SessionStore(tmp_path / "s.kohakutr")
    opened.init_meta("s", "agent", "", str(tmp_path), ["a"])
    yield opened
    opened.close()


class Log:
    """Writes rows of the second turn, branch by branch."""

    def __init__(self, store):
        self.store = store
        self.add("user_message", turn=1, content="hi")

    def add(self, kind, /, *, turn=2, branch=1, **data):
        path = [(1, 1)] if turn > 1 else []
        place = {"turn_index": turn, "branch_id": branch, "parent_branch_path": path}
        return self.store.append_event("a", kind, data, **place)[1]

    def round(self, text, calls=(), **place):
        start = self.add("assistant_round_start", **place)
        if text:
            self.add("text_chunk", content=text, **place)
        message = {"role": "assistant", "content": text}
        if calls:
            message["tool_calls"] = [
                {
                    "id": f"t_{job}",
                    "type": "function",
                    "function": {"name": "bash", "arguments": "{}"},
                }
                for job in calls
            ]
        self.add(
            "assistant_message", message=message, round_start_event_id=start, **place
        )
        for job in calls:
            ids = {"call_id": job, "tool_call_id": f"t_{job}"}
            self.add("tool_call", name="bash", args={}, **ids, **place)

    def result(self, job, output, **place):
        ids = {"call_id": job, "tool_call_id": f"t_{job}"}
        self.add("tool_result", name="bash", output=output, **ids, **place)

    def open(self, branch):
        self.add("user_input", branch=branch, content="question")
        self.add("user_message", branch=branch, content="question")

    def carry(self, source=1, target=2, **kept):
        self.open(target)
        carry_turn(self.store, "a", 2, (source, target), [(1, 1)], **kept)

    def rows(self, branch):
        return [
            row
            for row in self.store.get_events("a")
            if (row["turn_index"], row["branch_id"]) == (2, branch)
        ]


@pytest.fixture
def log(store):
    """Question, an answer with a tool of its own, a note, and the last answer."""
    log = Log(store)
    log.open(1)
    log.add("processing_start")
    log.round("looking", ["one", "slow"])
    log.result("one", "found")
    log.add("token_usage", prompt_tokens=7, completion_tokens=1, total_tokens=8)
    log.round("early")
    log.add("processing_end")
    log.add("turn_token_usage", prompt_tokens=7, completion_tokens=1)
    log.add("inbound_message", content="note")
    log.add("processing_start")
    return log


def said(rows):
    return [
        (m["role"], m["content"], len(m.get("tool_calls") or ()))
        for m in replay_with_settled_tools(rows)
    ]


def test_the_earlier_answer_is_read_from_the_new_branch(log):
    before = said(log.store.get_events("a"))
    log.round("last", ["two"])
    log.result("two", "gone")
    log.carry()
    assert said(log.store.get_events("a")) == before
    kinds = [row["type"] for row in log.rows(2)]
    assert not {"token_usage", "turn_token_usage"} & set(kinds)
    assert [k for k in kinds if k.startswith("processing")] == [
        "processing_start",
        "processing_end",
    ]
    assert "gone" not in str(log.rows(2))


def test_a_round_of_the_new_branch_names_its_own_start(log):
    log.carry()
    rows = {row["event_id"]: row for row in log.rows(2)}
    ends = [row for row in rows.values() if row["type"] == "assistant_message"]
    assert len(ends) == 2
    for end in ends:
        assert rows[end["round_start_event_id"]]["type"] == "assistant_round_start"
    assert all(row["parent_branch_path"] == [[1, 1]] for row in rows.values())
    assert all(row["spawned_in_turn"] == 2 for row in rows.values())


def test_the_copy_of_a_copy_is_the_same(log):
    log.round("last")
    log.carry()
    log.add("processing_start", branch=2)
    log.round("again", branch=2)
    log.carry(2, 3)
    own = ("event_id", "ts", "branch_id", "round_start_event_id")

    def plain(branch):
        return [
            {key: value for key, value in row.items() if key not in own}
            for row in log.rows(branch)
        ]

    assert plain(3) == [
        row
        for row in plain(2)
        if row.get("carried") or row["type"] in ("user_input", "user_message")
    ]


def test_results_that_came_during_the_last_answer(log):
    log.round("last", ["own", "dropped"])
    log.add("user_input_injected", content="and this")
    log.result("slow", "slow done")
    log.result("own", "own done")
    log.result("dropped", "dropped done")
    log.carry(jobs={"own"})
    text = [
        row.get("output") or row.get("content")
        for row in log.rows(2)
        if row["type"] in ("tool_result", "inbound_message", "user_input_injected")
    ]
    assert text == ["found", "note", "slow done", "own done", "and this"]


def test_the_tokens_of_a_sub_agent_stay_with_its_first_record(log):
    log.add("processing_end")
    log.add("subagent_call", job_id="agent_1", name="explore", task="look")
    log.add("subagent_result", job_id="agent_1", name="explore", total_tokens=50)
    log.add("processing_start")
    log.carry()
    [result] = [row for row in log.rows(2) if row["type"] == "subagent_result"]
    assert "total_tokens" not in result


def test_only_slips_of_kept_messages_are_repeated(log):
    log.add("slip", slip_id="kept", slip_text="x", source="s")
    log.add("slip", slip_id="gone", slip_text="y", source="s")
    log.add("slip", slip_id="user", slip_text="z", source="s", back=1)
    log.carry(slips={"kept"})
    slips = [row["slip_id"] for row in log.rows(2) if row["type"] == "slip"]
    assert slips == ["kept", "user"]


def test_widgets_and_pearls_of_an_earlier_answer_stay(store):
    log = Log(store)
    log.open(1)
    log.add("processing_start")
    page = {"sha256": "ab", "document_url": "u"}
    shown = {"renderer": "kt.app", "title": "Page", "spec": page, "state": {}}
    log.add("widget", widget_id="w1", **shown)
    version = {"pearl_id": "w1", "version_id": "v1", "kind": "page"}
    log.add("pearl_version", artifact="apps/docs/ab.html", title="Page", **version)
    log.add("processing_end")
    log.add("processing_start")
    log.add("widget", widget_id="w2", **shown)
    log.add("widget_state", widget_id="w1", state={"n": 1})
    log.add("widget_state", widget_id="w2", state={"n": 2})
    log.carry()
    kept = [
        (row["type"], row.get("widget_id"))
        for row in log.rows(2)
        if "widget" in row["type"]
    ]
    assert kept == [("widget", "w1"), ("widget_state", "w1")]
    [pearl] = list_pearls(store, "a")
    assert (pearl["pearl_id"], len(pearl["versions"])) == ("w1", 1)


def test_the_newest_state_of_an_inline_block_moves_along(log):
    [(block, _)] = block_ids(UI)
    log.round(UI)
    log.add("processing_end")
    log.add("processing_start")
    log.round("<ui><text>other</text></ui>")
    [(other, _)] = block_ids("<ui><text>other</text></ui>")
    for name, n in ((block, 1), (other, 5), (block, 2)):
        state = {"ui_turn": 2, "ui_branch": 1, "block": name, "state": {"n": n}}
        log.add("inline_ui_state", **state)
    log.carry()
    states = [
        (row["ui_branch"], row["block"], row["state"])
        for row in log.rows(2)
        if row["type"] == "inline_ui_state"
    ]
    assert states == [(2, block, {"n": 2})]


def test_a_turn_with_one_answer_has_nothing_to_repeat(store):
    log = Log(store)
    log.open(1)
    log.add("processing_start")
    log.round("only")
    log.carry()
    assert [row["type"] for row in log.rows(2)] == ["user_input", "user_message"]


@pytest.mark.parametrize(
    "rows, start",
    [
        ([], None),
        ([("user_message", False)], 2),
        ([("user_message", False), ("processing_start", False)], 2),
        ([("user_message", False), ("processing_start", True)], 3),
        (
            [
                ("user_message", False),
                ("processing_start", True),
                ("text_chunk", True),
                ("processing_start", False),
                ("text_chunk", False),
            ],
            4,
        ),
    ],
)
def test_where_the_last_answer_begins(rows, start):
    events = [
        {"type": kind, "event_id": number, "carried": carried}
        for number, (kind, carried) in enumerate(rows, start=1)
    ]
    assert last_answer_start(events) == start
