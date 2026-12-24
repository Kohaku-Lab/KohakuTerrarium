"""What a model reads of the calls it made, in both formats."""

import asyncio

import pytest

from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.jobs.job import JobResult
from kohakuterrarium.core.tools.results import put_results
from kohakuterrarium.llm.message import ImagePart, TextPart
from kohakuterrarium.modules.subagent.result import SubAgentResult

STOPPED = {"error": "stopped"}


@pytest.mark.parametrize(
    "result, state, words",
    [
        (JobResult("bash_x", output="hello", exit_code=0), "OK", ["hello"]),
        (JobResult("bash_x", output="hello"), "OK", ["hello"]),
        (JobResult("bash_x", output="bad", exit_code=2), "exit=2", ["bad"]),
        (JobResult("bash_x", error="boom", output="part"), "ERROR", ["boom", "part"]),
        (RuntimeError("crash"), "ERROR", ["crash"]),
        (asyncio.CancelledError(), "INTERRUPTED", []),
        (SubAgentResult(**STOPPED, interrupted=True), "INTERRUPTED", ["stopped"]),
        (SubAgentResult(**STOPPED, cancelled=True), "CANCELLED", ["stopped"]),
    ],
)
def test_a_result_answers_its_call(result, state, words):
    native, text = Conversation(), Conversation()
    for conversation, is_native in ((native, True), (text, False)):
        put_results(
            conversation,
            ["bash_x"],
            {"bash_x": result},
            {"bash_x": "call_1"},
            native=is_native,
        )
    (answer,), (feedback,) = native.get_messages(), text.get_messages()
    assert (answer.role, answer.tool_call_id) == ("tool", "call_1")
    assert feedback.role == "user"
    assert feedback.content.startswith(f"## bash_x - {state}\n")
    for word in words:
        assert word in answer.content and word in feedback.content
    ended_by_itself = state in ("OK", "exit=2")
    assert answer.content.lower().startswith(state.lower()) is not ended_by_itself


def test_pictures_of_a_result_stay_pictures_between_the_words_of_others():
    picture = ImagePart(url="file:///synthetic/page.png")
    results = {
        "show_1": JobResult("show_1", output=[TextPart(text="a page"), picture]),
        "bash_2": JobResult("bash_2", output="ok"),
    }
    conversation = Conversation()
    put_results(conversation, results, results, {}, native=False)
    (message,) = conversation.get_messages()
    assert [part for part in message.content if isinstance(part, ImagePart)] == [
        picture
    ]
    words = message.get_text_content()
    assert words.index("a page") < words.index("## bash_2 - OK")
