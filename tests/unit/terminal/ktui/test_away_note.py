"""The lines about a session on another machine, in a terminal."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.outputs.file_note import file_note_line
from kohakuterrarium.core.conversation.file_note import file_note_text
from kohakuterrarium.session.conversation.continuation import selected_history
from kohakuterrarium.terminal.ktui.history.replay import replay
from kohakuterrarium.terminal.ktui.remote.frames import (
    FrameDispatch,
    with_its_machine,
)
from tests.unit.terminal.ktui.test_messages import _View

NOTE = {
    "type": "file_note",
    "kind": "away",
    "machine": "bay",
    "since": 1_700_000_000.0,
    "until": 1_700_000_060.0,
    "messages": 2,
    "turn": 2,
    "here": 1,
    "there": 2,
    "last": [3, 1],
}


def _asks(event_id, text, turn, branch=1, path=()):
    return {
        "type": "user_input",
        "event_id": event_id,
        "content": text,
        "turn_index": turn,
        "branch_id": branch,
        "parent_branch_path": [list(pair) for pair in path],
    }


EVENTS = [
    _asks(1, "both", 1),
    _asks(2, "here", 2, 1, [(1, 1)]),
    _asks(3, "away", 2, 2, [(1, 1)]),
    _asks(4, "away too", 3, 1, [(1, 1), (2, 2)]),
    NOTE | {"event_id": 5},
    _asks(6, "here too", 3, 2, [(1, 1), (2, 1)]),
]


@pytest.mark.parametrize(
    ("branches", "said", "typed"),
    [
        ({1: 1, 2: 1, 3: 2}, ["both", None, "here", "here too"], "/branch 3 1"),
        ({1: 1, 2: 2, 3: 1}, ["both", None, "away", "away too"], "/branch 2 1"),
    ],
    ids=["here", "away"],
)
def test_the_line_stands_where_they_parted_and_leads_to_the_other_branch(
    branches, said, typed
):
    view = _View()
    replay(view, EVENTS, branch_view=branches, dividers=False)
    drawn = [call for call in view.rendered if call[0] in ("user_message", "notice")]
    assert [c[1] if c[0] == "user_message" else None for c in drawn] == said
    [line] = [call[1] for call in drawn if call[0] == "notice"]
    assert "bay" in line and typed in line

    # The other terminals draw the same rows in the same order.
    path = [(turn, branches[turn]) for turn in (1, 2)]
    agent = SimpleNamespace(
        _turn_index=3, _branch_id=branches[3], _parent_branch_path=path
    )
    rows = selected_history(agent, EVENTS)
    assert [row.get("content") for row in rows] == said
    assert typed in file_note_text(rows[1])


async def test_the_terminal_reads_the_history_again_when_the_line_comes():
    session = FrameDispatch()
    output = SimpleNamespace(on_activity_with_metadata=None)
    router = SimpleNamespace(default_output=output)
    agent = SimpleNamespace(output_router=router, shown_up_to=0)
    session.creatures = {"c": SimpleNamespace(name="far", agent=agent)}
    noted, read = [], []
    session.on_state = lambda level, text: noted.append(text)
    session.read_again = lambda: read.append(True)
    frame = {"type": "activity", "activity_type": "file_note", "source": "far"}
    await session.dispatch(frame | {"note": NOTE})
    assert read and "bay" in noted[0]


@pytest.mark.parametrize(("home", "named"), [("bay", True), ("_host", False)])
async def test_a_session_that_is_not_saved_says_on_which_machine(home, named):
    """The user would look for a full disk on the computer in front of them."""
    told = []
    output = SimpleNamespace(
        on_activity_with_metadata=lambda kind, detail, md: told.append(md["note"])
    )
    router = SimpleNamespace(default_output=output)
    agent = SimpleNamespace(output_router=router, shown_up_to=0)
    session = FrameDispatch()
    session.creatures = {"c": SimpleNamespace(name="far", agent=agent, home=home)}
    note = {"kind": "not_saved", "error": "disk full"}
    frame = {"type": "activity", "activity_type": "file_note", "source": "far"}
    await session.dispatch(frame | {"note": note})
    drawn = _View()
    history = [with_its_machine({"type": "file_note", "event_id": 1, **note}, home)]
    replay(drawn, history, dividers=False)
    [line] = [call[1] for call in drawn.rendered if call[0] == "notice"]
    assert line == file_note_line(told[0]) and "disk full" in line
    assert ("bay" in line) is named
