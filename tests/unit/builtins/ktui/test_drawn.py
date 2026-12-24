"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.drawn`."""

from kohakuterrarium.builtins.ktui.drawn import Drawn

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
