"""Unit tests for :mod:`kohakuterrarium.terminal.ktui.view.drawn`."""

from types import SimpleNamespace

from kohakuterrarium.builtins.outputs.file_note import file_note_line
from kohakuterrarium.modules.user_command.base import UserCommandResult
from kohakuterrarium.session.command_answers import keep_answer
from kohakuterrarium.terminal.ktui.history.replay import replay
from kohakuterrarium.terminal.ktui.history.spent import Usage
from kohakuterrarium.terminal.ktui.view.drawn import Drawn, Recorded

FIRST = [
    ("user_message", ("hi", None, 1)),
    ("text", ("one two",)),
    ("assistant_end", ()),
]


def _drawn(*calls) -> Drawn:
    drawn = Drawn()
    for method, args in calls:
        drawn.note(method, args)
    return drawn


def test_only_what_came_later_is_missing():
    drawn = _drawn(*FIRST, ("tool_start", ("t1", "bash", "", False)))
    later = [
        ("tool_start", ("t1", "bash", "", False)),
        ("tool_end", ("t1", "bash", "ok")),
        ("user_message", ("more", None, 2)),
    ]
    assert drawn.missing([*FIRST, *later]) == [("assistant_end", ()), *later[1:]]


def test_what_ended_between_two_texts_of_a_reply_is_drawn_and_nothing_twice():
    called = [("tool_start", ("t1", "bash", "", False))]
    told = ("markdown_notice", ("/status", "all well", False))
    shown = _drawn(*FIRST[:2], *called, told)
    told = ("markdown_notice", ("status", "all well", False))
    ended = [
        ("tool_end", ("t1", "bash", "ok")),
        ("notice", ("cut off", "muted", None)),
        ("text", ("three",)),
    ]
    assert shown.missing([*FIRST[:2], *called, told, *ended]) == ended
    assert shown.missing([*FIRST[:2], *called, told]) == []


def test_a_command_is_no_difference_and_another_branch_is():
    assert _drawn(*FIRST, ("user_message", ("/jobs", None))).missing(FIRST) is not None
    other = [FIRST[0], ("text", ("something else",))]
    assert _drawn(*FIRST).missing(other) is None


def test_a_reply_cut_off_goes_on_where_it_stopped():
    cut = _drawn(FIRST[0], ("text", ("one t",)))
    assert cut.missing(FIRST) == [("text", ("wo",)), ("assistant_end", ())]
    # still being written: the history has nothing of it, the server sends it whole
    assert cut.missing(FIRST[:1], running=True) == []
    assert cut.beyond("one two three") == "wo three"
    # what stands between two words is drawn once, on whichever side of the cut it came
    for parts, whole, rest in (
        (["one "], "one two", "two"),
        (["one", " "], "one two", "two"),
        (["one"], "one two", " two"),
        (["one\n"], "one\n\n    two", "\n    two"),
    ):
        cut = _drawn(FIRST[0], *(("text", (part,)) for part in parts))
        assert cut.missing([FIRST[0], ("text", (whole,))]) == [("text", (rest,))]
        assert cut.beyond(whole) == rest
    # another reply than the one shown is drawn whole
    assert cut.beyond("four") == "four"


def test_the_same_line_a_second_time_is_drawn_again():
    noted = ("notice", ("cut off", "muted", None))
    again = [("user_message", ("more", None, 2)), ("text", ("three",)), noted]
    assert _drawn(*FIRST, noted, *again[:2]).missing([*FIRST, noted, *again]) == [noted]
    # a turn's time differs a little in the history and is said once
    timed = [("turn_took", (seconds,)) for seconds in (95.1, 95.4)]
    assert _drawn(*FIRST, timed[0]).missing([*FIRST, timed[1]])[1:] == []
    # and not one that is drawn already
    assert _drawn(*FIRST, noted, *again).missing([*FIRST, noted, *again]) == []


def test_only_the_turn_that_goes_on_has_calls_that_run():
    log = []
    for turn, call in enumerate(("cut_off", "beside", "now"), 1):
        at = {"turn_index": turn, "branch_id": 1, "ts": turn * 10.0}
        log += [
            {"type": "user_input", "content": f"turn {turn}", **at},
            {"type": "user_message", "content": f"turn {turn}", **at},
            {"type": "processing_start", **at},
            {"type": "tool_call", "name": "bash", "call_id": call, "args": {}, **at},
        ]
    view = Recorded(Usage())
    replay(view, log, running=True, background=["beside"])
    calls = [(m, args[0]) for m, args in view.calls if m.startswith("tool_")]
    assert calls == [
        ("tool_start", "cut_off"),
        ("tool_end", "cut_off"),
        ("tool_runs", "beside"),
        ("tool_runs", "now"),
    ]
    # what was said before ends above the question that is being answered
    drawn = [args for m, args in view.calls if m in ("divider", "user_message")]
    ended = drawn.index(("resume complete",))
    assert [args[0] for args in drawn[ended:]] == ["resume complete", "turn 3"]


def test_a_call_that_a_restart_killed_stands_in_the_turn_that_made_it():
    log = []
    for turn, words in enumerate(("start both", "and then?"), 1):
        at = {"turn_index": turn, "branch_id": 1, "ts": turn * 10.0}
        log += [
            {"type": "user_input", "content": words, **at},
            {"type": "user_message", "content": words, **at},
            {"type": "processing_start", **at},
        ]
        if turn == 1:
            run = {"name": "explore", "task": "look", "job_id": "run"}
            log += [
                {
                    "type": "tool_call",
                    "name": "bash",
                    "call_id": "cmd",
                    "args": {},
                    **at,
                },
                {"type": "subagent_call", **run, **at},
            ]
        log += [
            {"type": "text_chunk", "content": f"answer {turn}", **at},
            {"type": "processing_end", **at},
        ]
        if turn == 1:
            log.append({"type": "file_note", "kind": "cut_off", **at})
    shown = {"user_message", "text", "tool_end", "subagent_end", "notice"}

    def drawn(**how):
        view = Recorded(Usage())
        replay(view, log, **how)
        return [str(args[0]) for m, args in view.calls if m in shown]

    note = file_note_line({"kind": "cut_off"})
    said = ["start both", "answer 1", "cmd", "run", note, "and then?", "answer 2"]
    assert drawn() == said
    assert drawn(running=True) == said
    still = drawn(background=["cmd", "run"])
    assert still == ["start both", "answer 1", note, "and then?", "answer 2"]


def test_a_saved_answer_with_data_stands_before_what_its_command_did():
    log = [{"type": "compact_start", "round": 1, "ts": 11.0}]
    agent = SimpleNamespace(
        _session_output=SimpleNamespace(
            record_answer=lambda kind, row: log.append(
                {"type": kind, "ts": 12.0, **row}
            )
        )
    )
    answer = UserCommandResult(output="Started.", data={"round": 1}, given_at=10.0)
    keep_answer(agent, "/compact", answer)
    log.append({"type": "compact_complete", "round": 1, "summary": "Moss.", "ts": 13.0})
    view = Recorded(Usage())
    replay(view, log)
    shown = [m for m, _ in view.calls if m in ("markdown_notice", "compact_end")]
    assert shown == ["markdown_notice", "compact_end"]
