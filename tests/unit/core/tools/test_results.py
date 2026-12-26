"""What a model reads of the calls it made, in both formats."""

import asyncio

import pytest

from kohakuterrarium.core.jobs.ending import ending_of
from kohakuterrarium.core.jobs.job import JobResult
from kohakuterrarium.core.loop.calls import ModelCall
from kohakuterrarium.core.tools.results import result_messages
from kohakuterrarium.llm.message import ImagePart, TextPart
from kohakuterrarium.modules.subagent.result import SubAgentResult

STOPPED = {"error": "stopped"}


def _ended(result, *, job="bash_x", call_id="") -> ModelCall:
    """A call of ``bash`` that has ended with ``result``."""
    ending = ending_of(job, result)
    return ModelCall(job, "tool", "bash", None, call_id, ending=ending)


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
    # The service has a name for the first call; the second stood in the text.
    calls = [_ended(result, call_id="call_1"), _ended(result)]
    answer, feedback = result_messages(calls)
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
    (message,) = result_messages(_ended(one, job=one.job_id) for one in results)
    assert [part for part in message.content if isinstance(part, ImagePart)] == [
        picture
    ]
    words = message.get_text_content()
    assert words.index("a page") < words.index("## bash_2 - OK")
