"""What a start reads of a session's last run: the right answers, from the end of the log."""

import re

import pytest
from kohakuvault import KVault

import kohakuterrarium.session.job_reaper as job_reaper
import kohakuterrarium.session.run_state as rs
import kohakuterrarium.session.typed_inputs as typed_inputs
import kohakuterrarium.session.unread_mail as unread_mail
from kohakuterrarium.core.slips.saved import slips_key
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.vault.io import key_text
from kohakuterrarium.studio.sessions.live.run_classes import read_whole_run
from kohakuterrarium.terrarium.session.coord import merge_session_stores
from tests.helpers.sessions.session_formats import store_whole

LONG = 90
_AN_EVENT = re.compile(r":e\d{6}\Z")


class Record:
    """A session of ``a`` and ``b``, written with a clock of its own, one process at a time."""

    def __init__(self, path, monkeypatch):
        self.path, self.now, self.turn = path, 1000.0, {"a": 0, "b": 0}
        self._patch, self._calls = monkeypatch, 0
        monkeypatch.setattr("time.time", lambda: self.now)
        self.store = SessionStore(str(path))
        self.store.init_meta("s", "terrarium", "", ".", ["a", "b"])
        self.boot("one")

    def boot(self, name, hosted=True):
        """The process ``name`` runs the session from now on."""
        self.now += 100
        self._patch.setattr(rs, "BOOT_ID", name)
        self._patch.setattr(rs, "BOOT_AT", self.now)
        rs.thaw(self.store)
        if hosted:
            rs.set_lifecycle(self.store, live=True)
            rs.settle_owed(self.store)

    def add(self, agent, kind, **fields):
        self.now += 1
        place = {"turn_index": self.turn[agent], "branch_id": 1}
        self.store.append_event(agent, kind, fields, **place)

    def opens(self, agent, kind="user_message", **fields):
        self.turn[agent] += 1
        rs.write_run(self.store, agent, rs.STARTED, now=self.now)
        self.add(agent, kind, **{"content": "go", **fields})
        self.add(agent, "processing_start")
        self.add(agent, "assistant_round_start")

    def calls(self, agent, job, **fields):
        self.add(agent, "tool_call", name="bash", call_id=job, args={}, **fields)

    def says(self, agent, text):
        self.add(agent, "assistant_message", message={"content": text})

    def ends(self, agent):
        self.says(agent, "done")
        self.add(agent, "processing_end")
        rs.write_run(self.store, agent, rs.IDLE, now=self.now)

    def turns(self, agent="a", count=LONG):
        for _ in range(count):
            self.opens(agent)
            job = f"done-{self._calls}"
            self._calls += 1
            self.calls(agent, job)
            self.add(agent, "tool_result", call_id=job, output="x" * 200)
            self.add(agent, "assistant_round_start")
            self.ends(agent)

    def mail(self, agent, *ids):
        waiting = [{"id": one, "text": f"text of {one}"} for one in ids]
        unread_mail.keep(self.store, agent, waiting)

    def types(self, agent, input_id):
        self.now += 1
        typed_inputs.take(self.store, agent, {"id": input_id, "content": "hello"})

    def answers(self, agent, **asked):
        spec = {"kind": "confirm", "title": "May I?", **asked}
        self.add(agent, "widget", widget_id="q_0a1b2c-1", renderer="kt.card", spec=spec)
        self.add(
            agent,
            "widget_close",
            widget_id="q_0a1b2c-1",
            reason="replied",
            action_id="yes",
            values={},
        )

    def close(self):
        self.store.close(update_status=False)


def nothing(run):
    run.turns()


def a_turn_and_a_job_from_long_ago(run):
    run.opens("a")
    run.calls("a", "early", background=True)
    run.ends("a")
    run.turns()
    run.opens("a")
    run.calls("a", "late")


def jobs_that_ended(run):
    run.opens("a")
    run.calls("a", "told-later", background=True)
    run.calls("a", "stopped by the user")
    run.add("a", "tool_result", call_id="stopped by the user", cancelled=True)
    run.ends("a")
    run.turns()
    run.add("a", "background_result", job_id="told-later")


def jobs_of_former_processes(run):
    run.calls("a", "of one")
    run.boot("two")
    run.calls("a", "reported")
    run.calls("a", "in a slip")
    run.turns()
    job_reaper.mark_reaped(run.store, "a", ["reported"])
    slip = {"source": "x", "meta": {job_reaper.TOLD_JOBS: ["in a slip"]}}
    run.store.state[slips_key("a")] = [slip]


def a_shutdown_in_order(run):
    run.opens("a")
    run.calls("a", "early", background=True)
    run.ends("a")
    run.turns()
    run.opens("a")
    for number in range(20):
        run.calls("a", f"torn-{number:02}")
    rs.mark_shutdown(run.store)
    for number in range(20):
        run.add("a", "tool_result", call_id=f"torn-{number:02}", cancelled=True)
    run.add("a", "tool_result", call_id="early", interrupted=True)


def typed_and_heard_long_ago(run):
    run.types("a", "heard")
    run.opens("a", pending_id="heard")
    run.types("a", "joined")
    run.add("a", "user_input_injected", content="hello", pending_id="joined")
    run.ends("a")
    run.turns()


def typed_and_waiting(run):
    run.opens("a")
    run.types("a", "p1")
    run.add("a", "user_input", content="hello", pending_id="p1")
    run.types("a", "p2")


def left_unsent_by_an_earlier_process(run):
    typed_inputs.leave_unsent(
        run.store, "a", {"id": "p1", "content": "hello", "boot_id": "", "ts": 0.0}
    )
    run.turns()
    run.boot("two")
    run.turns()


def mail_unread(run):
    run.turns()
    run.mail("a", "m1", "m2")
    run.opens("a", "inbound_message", pending_id="m1")


def mail_read_long_ago_by_an_earlier_process(run):
    run.mail("a", "m1", "m2")
    run.opens("a", "inbound_message", pending_id="m1")
    run.boot("two")
    run.turns()


def mail_read_long_ago_by_this_process(run):
    run.mail("a", "m1", "m2")
    run.opens("a", "inbound_message", pending_id="m1")
    run.ends("a")
    run.turns()


def mail_read_while_the_clock_was_set_back(run):
    run.turns()
    run.mail("a", "m1", "m2")
    run.now -= 5000
    run.opens("a", "inbound_message", pending_id="m1")
    run.ends("a")
    run.turns(count=20)


def an_answer_that_was_not_read(run):
    run.turns()
    run.opens("a")
    run.answers("a")


def an_answer_that_a_call_was_given(run):
    run.opens("a")
    run.calls("a", "asks")
    run.answers("a", wait=True, job_id="asks")
    run.add("a", "tool_result", call_id="asks")
    run.ends("a")


def an_answer_that_a_message_told(run):
    run.opens("a")
    run.answers("a")
    run.ends("a")
    run.opens("a", pending_id="answer_q_0a1b2c-1")
    run.ends("a")
    run.turns(count=5)


def a_whole_answer_nobody_got(run):
    run.turns()
    run.opens("a")
    run.says("a", "the report")


def a_whole_answer_that_was_read(run):
    run.opens("a")
    run.says("a", "the report")
    run.opens("b", "inbound_message", content="a said: the report")
    run.ends("b")
    run.turns("b", 5)


def a_whole_answer_that_waits(run):
    run.opens("a")
    run.says("a", "the report")
    unread_mail.keep(run.store, "b", [{"id": "m1", "text": "a said: the report"}])


def one_did_nothing_while_the_other_worked(run):
    run.opens("b")
    run.calls("b", "early")
    run.mail("b", "m1")
    run.turns()


def a_terminal_ran_it_last(run):
    run.calls("a", "of the server")
    run.turns(count=5)
    rs.mark_shutdown(run.store)
    run.boot("two", hosted=False)
    run.opens("a")
    run.calls("a", "of the terminal")
    run.ends("a")
    run.turns()
    run.opens("a")


def killed_again_before_anybody_was_told(run):
    run.opens("a")
    run.calls("a", "early")
    run.mail("a", "m1")
    run.turns("b")
    run.boot("two", hosted=False)
    rs.set_lifecycle(run.store, live=True)


def renamed_on_the_way(run):
    """As a KT did it that moved the later records to the new name."""
    run.opens("a")
    run.calls("a", "early")
    run.mail("a", "m1", "m2")
    run.add("a", "inbound_message", content="m1", pending_id="m1")
    run.ends("a")
    run.turn["new"] = run.turn["a"]
    run.turns("new")
    run.calls("new", "late")
    named = [("a_00", "new", "a"), ("b_00", "b", "b")]
    run.store.meta["live_graph_manifest"] = {
        "creatures": [
            {"creature_id": one, "name": name, "config_name": config}
            for one, name, config in named
        ]
    }


def merged_with_another_session(run):
    run.opens("b")
    run.mail("b", "m1")
    run.turns()
    of_a, run.path = run.store, run.path.with_name("merged.kohakutr")
    other = SessionStore(str(run.path.with_name("other.kohakutr")))
    other.init_meta("o", "agent", "", ".", ["c"])
    run.store, run.turn["c"] = other, 0
    run.turns("c")
    live = {of_a: ["a", "b"], other: ["c"]}
    run.store = merge_session_stores([of_a, other], run.path, live)
    of_a.close(update_status=False)
    other.close(update_status=False)
    run.store.meta["agents"] = ["a", "b", "c"]
    rs.set_lifecycle(run.store, live=True)
    run.opens("c")
    run.calls("c", "early", background=True)
    run.ends("c")
    run.turns("a", 20)
    run.turns("c", 20)


UNREAD = {"mail": {"a": ["m2"]}}
CUT = {"a": "interrupted"}
SAID = {"said": "the report"}
CASES = [
    (nothing, {}),
    (
        a_turn_and_a_job_from_long_ago,
        {"classes": CUT, "jobs": {"a": ["early", "late"]}},
    ),
    (jobs_that_ended, {}),
    (jobs_of_former_processes, {}),
    (
        a_shutdown_in_order,
        {
            "classes": CUT,
            "jobs": {"a": ["early", *(f"torn-{n:02}" for n in range(20))]},
        },
    ),
    (typed_and_heard_long_ago, {}),
    (typed_and_waiting, {"classes": CUT, "inputs": {"a": ["p1", "p2"]}}),
    (left_unsent_by_an_earlier_process, {"inputs": {"a": ["p1"]}}),
    (mail_unread, {"classes": CUT, **UNREAD}),
    (mail_read_long_ago_by_an_earlier_process, UNREAD),
    (mail_read_long_ago_by_this_process, UNREAD),
    (mail_read_while_the_clock_was_set_back, UNREAD),
    (
        an_answer_that_was_not_read,
        {"classes": CUT, "inputs": {"a": ["answer_q_0a1b2c-1"]}},
    ),
    (an_answer_that_a_call_was_given, {}),
    (an_answer_that_a_message_told, {}),
    (
        a_whole_answer_nobody_got,
        {"classes": CUT, "words": {"a": {**SAID, "received": False}}},
    ),
    (
        a_whole_answer_that_was_read,
        {"classes": CUT, "words": {"a": {**SAID, "received": True}}},
    ),
    (
        a_whole_answer_that_waits,
        {
            "classes": CUT,
            "words": {"a": {**SAID, "received": True}},
            "mail": {"b": ["m1"]},
        },
    ),
    (
        one_did_nothing_while_the_other_worked,
        {
            "classes": {"b": "interrupted"},
            "jobs": {"b": ["early"]},
            "mail": {"b": ["m1"]},
        },
    ),
    (a_terminal_ran_it_last, {"classes": CUT, "jobs": {"a": ["of the terminal"]}}),
    (
        renamed_on_the_way,
        {"jobs": {"a": ["early", "late"]}, "mail": {"a": ["m2"]}},
    ),
    (
        merged_with_another_session,
        {
            "classes": {"b": "interrupted"},
            "jobs": {"c": ["early"]},
            "mail": {"b": ["m1"]},
        },
    ),
    (
        killed_again_before_anybody_was_told,
        {"classes": CUT, "jobs": {"a": ["early"]}, "mail": {"a": ["m1"]}},
    ),
]


def _found(path):
    run = read_whole_run(path)
    found = {
        "classes": {name: how for name, how in run["classes"].items() if how != "idle"},
        "words": run["words"],
    }
    for what, key in (("jobs", "job_id"), ("inputs", "id"), ("mail", "id")):
        rows = run[what].items()
        found[what] = {name: [one[key] for one in left] for name, left in rows}
    return {what: left for what, left in found.items() if left}


@pytest.mark.parametrize("version", [4, 3, 2])
@pytest.mark.parametrize("case, left", CASES, ids=[one.__name__ for one, _ in CASES])
def test_what_the_last_run_left_open_is_found(
    tmp_path, monkeypatch, case, left, version
):
    run = Record(tmp_path / "s.kohakutr", monkeypatch)
    case(run)
    run.close()
    if version < 4:
        store_whole(run.path, version)
    monkeypatch.setattr(rs, "BOOT_ID", "now")
    assert _found(run.path) == left


def test_a_start_reads_what_was_left_open_however_long_the_record_is(
    tmp_path, monkeypatch
):
    read = []
    get_many = KVault.get_many

    def counted(table, keys, *args, **kwargs):
        keys = list(keys)
        read.extend(key for key in map(key_text, keys) if _AN_EVENT.search(key))
        return get_many(table, keys, *args, **kwargs)

    counts = []
    for length in (450, 900):
        run = Record(tmp_path / f"{length}.kohakutr", monkeypatch)
        run.opens("a")
        run.calls("a", "early", background=True)
        run.ends("a")
        run.turns(count=length)
        run.boot("two")
        rs.set_lifecycle(run.store, live=True)
        run.turns(count=5)
        run.mail("a", "m1")
        run.opens("a")
        run.answers("a")
        run.types("a", "p1")
        run.calls("a", "late")
        run.close()
        monkeypatch.setattr(rs, "BOOT_ID", "now")
        read.clear()
        with monkeypatch.context() as watched:
            watched.setattr(KVault, "get_many", counted)
            assert _found(run.path) == {
                "classes": CUT,
                "jobs": {"a": ["late"]},
                "inputs": {"a": ["answer_q_0a1b2c-1", "p1"]},
                "mail": {"a": ["m1"]},
            }
        counts.append(len(read))
    assert 0 < counts[0] < 1000 and counts[1] == counts[0]


def test_what_was_read_is_forgotten_once_the_next_process_has_told_the_rest(
    tmp_path, monkeypatch
):
    run = Record(tmp_path / "s.kohakutr", monkeypatch)
    mail_unread(run)
    unread = {one["id"] for one in unread_mail.left_unread(run.store, "a")}
    run.boot("two")
    run.mail("a", "m3")
    unread_mail.forget_read(run.store, "a", unread)
    left = [one["id"] for one in run.store.state["mail:a"]]
    run.close()
    assert left == ["m2", "m3"]
