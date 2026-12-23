"""When a lesson has happened, read from the practice session itself."""

import pytest

from kohakuterrarium.llm.demo.script import CHECK_DONE, CHECK_TOOL
from kohakuterrarium.llm.message import Message
from kohakuterrarium.studio.setup.tutorial.lessons import (
    LESSONS,
    Scene,
    following,
    lesson,
)

ASKED = Message(role="user", content="run it")
STARTED = Message(role="tool", name=CHECK_TOOL, content="running in background")
SAID = Message(role="assistant", content="It runs.")
ALSO = Message(role="user", content="and what now?")
ANSWER = Message(role="assistant", content="This.")
DONE = Message(role="user", content=f"[Tool completed]\n{CHECK_DONE}")


@pytest.mark.parametrize(
    ("messages", "happened"),
    [
        ((ASKED, SAID), False),
        ((ASKED, STARTED, SAID), False),
        ((ASKED, STARTED, SAID, ALSO), False),
        ((ASKED, STARTED, SAID, ALSO, ANSWER), True),
        ((ASKED, STARTED, SAID, ALSO, ANSWER, DONE, ANSWER), True),
        ((ASKED, STARTED, SAID, DONE, ANSWER), False),
        ((ASKED, STARTED, SAID, DONE, ANSWER, ALSO, ANSWER), False),
    ],
)
def test_background_needs_an_answer_while_the_check_runs(messages, happened):
    background = lesson("background")
    assert background.happened(Scene(messages)) is happened
    running = STARTED in messages and DONE not in messages
    assert background.step(Scene(messages)).name == (
        "meanwhile" if running else "check"
    )


def test_a_check_nobody_asked_during_can_be_run_again():
    background = lesson("background")
    missed = (ASKED, STARTED, SAID, DONE, ANSWER)
    again = (*missed, ASKED, STARTED, SAID)
    assert background.step(Scene(again)).name == "meanwhile"
    assert not background.happened(Scene(again))
    assert background.happened(Scene((*again, ALSO, ANSWER)))
    assert background.happened(Scene((*again, ALSO, ANSWER, DONE, ANSWER)))


def test_a_write_counts_whatever_the_answer_was():
    approval = lesson("approval")
    call = Message(role="assistant", content="", tool_calls=[{"id": "1"}])
    refused = Message(role="tool", name="write", content="ERROR: permgate: denied")
    assert not approval.happened(Scene((ASKED, call)))
    assert approval.happened(Scene((ASKED, call, refused)))


def test_the_channel_needs_somebody_else():
    channel = lesson("channel")
    assert not channel.happened(Scene(speakers=("guide",)))
    assert channel.happened(Scene(speakers=("guide", "reviewer")))


def test_the_card_comes_after_the_first_answer():
    creature = lesson("creature")
    assert creature.step(Scene((ASKED,))).name == "look"
    assert creature.step(Scene((ASKED, ANSWER))).name == "creature"


def test_the_lessons_follow_each_other():
    order = [LESSONS[0].id]
    while name := following(order[-1]):
        order.append(name)
    assert order == [item.id for item in LESSONS] and following("x") == ""
