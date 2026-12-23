"""``terrarium/service/direct.py``: words to a creature and answers to its questions."""

import asyncio

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.service.direct import (
    answer_question,
    close_question,
    find_question,
    question_of,
    send_direct,
)
from kohakuterrarium.testing.llm import ScriptedLLM

from tests.helpers.waiting import wait_until

YES_NO = [{"id": "yes", "label": "Do it"}, {"id": "no", "label": "Leave it"}]


@pytest.fixture
async def asker():
    """An engine with one creature that can be made to ask."""
    engine = Terrarium()
    creature = await engine.add_creature(
        AgentConfig(name="worker", tools=[], plugins=[]),
        llm=ScriptedLLM(["OK"]),
        io="headless",
    )
    asked = []

    async def ask(kind, **payload):
        event = OutputEvent(type=kind, id="q1", interactive=True, payload=payload)
        task = asyncio.create_task(creature.agent.output_router.emit_and_wait(event))
        asked.append(task)
        return await wait_until(lambda: question_of(creature)), task

    yield engine, creature, ask
    for task in asked:
        task.cancel()
    await engine.shutdown()


async def test_free_words_answer_a_question_without_choices(asker):
    engine, creature, ask = asker
    assert question_of(creature) is None
    question, waiting = await ask("ask_text", prompt="Which colour?")
    assert (question.text, question.choices) == ("Which colour?", ())
    assert find_question(engine, question.id).creature is creature
    answer_question(question, "blue", user="Ruby")
    reply = await waiting
    assert (reply.values, reply.user) == ({"text": "blue"}, "Ruby")
    with pytest.raises(NotFoundError):
        answer_question(question, "red", user="Ruby")
    with pytest.raises(NotFoundError):
        find_question(engine, question.id)


@pytest.mark.parametrize(
    ("kind", "payload", "text", "expected"),
    [
        ("card", {"title": "Go?", "actions": YES_NO}, " do it ", ("yes", {})),
        ("confirm", {"prompt": "Go?"}, "no", ("cancel", {})),
        (
            "selection",
            {"prompt": "Go?", "options": YES_NO},
            "no",
            ("submit", {"selected": "no"}),
        ),
        (
            "selection",
            {"prompt": "Go?", "options": YES_NO, "multi": True},
            "yes",
            ("submit", {"selected": ["yes"]}),
        ),
    ],
)
async def test_a_choice_is_named_by_its_id_or_label(
    asker, kind, payload, text, expected
):
    _, _, ask = asker
    question, waiting = await ask(kind, **payload)
    assert question.text == "Go?"
    with pytest.raises(InvalidRequestError, match="Answer with one of"):
        answer_question(question, "perhaps", user="Ruby")
    answer_question(question, text, user="Ruby")
    reply = await waiting
    assert (reply.action_id, reply.values) == expected


async def test_closing_ends_the_wait_as_a_timeout(asker):
    _, _, ask = asker
    question, waiting = await ask("ask_text", prompt="Which colour?")
    assert await close_question(question, user="Ruby") is True
    assert (await asyncio.wait_for(waiting, 5)).is_timeout
    assert await close_question(question, user="Ruby") is False


async def test_a_message_carries_its_sender(asker):
    _, creature, _ = asker
    send_direct(creature, "count", sender="Ruby", kind="kt_send")
    conversation = creature.agent.controller.conversation
    await wait_until(
        lambda: any(
            "[direct from Ruby] count" in str(m)
            for m in conversation.snapshot_messages()
        )
    )
