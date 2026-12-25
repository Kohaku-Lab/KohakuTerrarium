"""What a model reads of the calls it made, in both formats."""

import asyncio

import pytest

from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.jobs.ending import ending_of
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
        (JobResult("bash_x", output="bad", exit_code=2), "ERROR", ["code 2", "bad"]),
        (JobResult("bash_x", error="boom", output="part"), "ERROR", ["boom", "part"]),
        (RuntimeError("crash"), "ERROR", ["crash"]),
        (asyncio.CancelledError(), "INTERRUPTED", []),
        (SubAgentResult(**STOPPED, interrupted=True), "INTERRUPTED", ["stopped"]),
        (SubAgentResult(**STOPPED, cancelled=True), "CANCELLED", ["stopped"]),
    ],
)
def test_a_result_answers_its_call(result, state, words):
    native, text = Conversation(), Conversation()
    call = {"id": "call_1", "type": "function", "function": {"name": "bash"}}
    native.append("assistant", "", tool_calls=[call])
    for conversation, is_native in ((native, True), (text, False)):
        put_results(
            conversation,
            [ending_of("bash_x", result)],
            {"bash_x": "call_1"},
            native=is_native,
        )
    (_, answer), (feedback,) = native.get_messages(), text.get_messages()
    assert (answer.role, answer.tool_call_id) == ("tool", "call_1")
    assert feedback.role == "user"
    assert feedback.content.startswith(f"## bash_x - {state}\n")
    for word in words:
        assert word in answer.content and word in feedback.content
    assert answer.content.lower().startswith(state.lower()) is (state != "OK")


def test_pictures_of_a_result_stay_pictures_between_the_words_of_others():
    picture = ImagePart(url="file:///synthetic/page.png")
    results = [
        JobResult("show_1", output=[TextPart(text="a page"), picture]),
        JobResult("bash_2", output="ok"),
    ]
    endings = [ending_of(result.job_id, result) for result in results]
    conversation = Conversation()
    put_results(conversation, endings, {}, native=False)
    (message,) = conversation.get_messages()
    assert [part for part in message.content if isinstance(part, ImagePart)] == [
        picture
    ]
    words = message.get_text_content()
    assert words.index("a page") < words.index("## bash_2 - OK")
