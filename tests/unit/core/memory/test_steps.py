"""Unit tests for :mod:`kohakuterrarium.core.memory.steps`."""

import itertools

import pytest

from kohakuterrarium.core.memory.model import CREATURE, NoteChange
from kohakuterrarium.core.memory.steps import left_behind, steps_of
from kohakuterrarium.core.memory.store import Notes, NotesHost

PLAN = "- [ ] parser in src/parser.py\n- [ ] report in src/report.py\n- [ ] tell Ann"
TICKED = PLAN.replace("[ ] report", "[x] report")
REOPENED = PLAN + "\n- [ ] ship"


class Creature:
    """One whose conversation is a list of turns and branches."""

    def __init__(self, path):
        self.path = path


def _notes(creature):
    notes = Notes()
    host = NotesHost(lambda one: one.path, lambda one: one.path[-1], print, print)
    notes.bind(creature, host)
    return notes


def _left(turns):
    """The steps left behind when each turn wrote the plan and changed files."""
    creature, clock = Creature([]), itertools.count(1)
    notes = _notes(creature)
    for turn, done in enumerate(turns, 1):
        creature.path.append((turn, 1))
        for one in done if isinstance(done, list) else [done]:
            at = float(next(clock))
            if "[" in one:
                notes.load([NoteChange("plan", one, CREATURE, (turn, 1), at=at)])
            elif one:
                notes.load_files([[one, turn, 1, at]])
    return [step.words for step in left_behind(notes, notes.get("plan"))]


PARSER, REPORT = "C:\\w\\src\\parser.py", "/w/src/report.py"


@pytest.mark.parametrize(
    "turns, left",
    [
        # Its file changed, then another, and three turns went by.
        ([PLAN, PARSER, REPORT, "", ""], ["parser in src/parser.py"]),
        ([[PLAN, PARSER, REPORT], "", "", ""], ["parser in src/parser.py"]),
        ([PLAN, PARSER, REPORT, ""], []),
        # Still at it: nothing else changed since, or the file changed again.
        ([PLAN, PARSER, "", "", "", ""], []),
        ([PLAN, PARSER, REPORT, "", PARSER, REPORT], []),
        # Changed only before the step was planned, or by another file of that name.
        ([PARSER, REPORT, PLAN, "", "", "", ""], []),
        ([PLAN, "/w/src/my_parser.py", REPORT, "", "", ""], []),
        # Ticked and opened anew: what was done before does not count.
        ([PLAN, PARSER, PLAN.replace("[ ]", "[x]"), REOPENED, REPORT, "", ""], []),
        # Without a file: a later step was ticked, not so from the beginning.
        (
            ["- [ ] ask Ann\n- [ ] go", "- [ ] ask Ann\n- [x] go", "", "", ""],
            ["ask Ann"],
        ),
        (["- [ ] ask Ann\n- [ ] go", "- [ ] ask Ann\n- [x] go", "", ""], []),
        (["- [ ] ask Ann\n- [x] go", "", "", "", ""], []),
        # One that names a file waits for the file.
        ([PLAN, TICKED, "", "", "", ""], []),
    ],
)
def test_a_step_is_left_behind_when_the_work_went_on_after_it(turns, left):
    assert _left(turns) == left


def test_a_replaced_branch_has_done_no_work():
    agent = Creature([(1, 1)])
    notes = _notes(agent)
    notes.write("plan", PLAN, CREATURE)
    agent.path.append((2, 1))
    notes.file_changed(PARSER)
    notes.file_changed(REPORT)
    agent.path += [(3, 1), (4, 1), (5, 1)]
    assert len(left_behind(notes, notes.get("plan"))) == 1
    agent.path[1] = (2, 2)
    assert left_behind(notes, notes.get("plan")) == []


def test_steps_are_lines_with_a_box():
    text = "# Plan\n1. [x] one\n  * [ ] two\n- three\n[ ] four\n- [X] five"
    found = [(step.words, step.done) for step in steps_of(text)]
    assert found == [("one", True), ("two", False), ("five", True)]
