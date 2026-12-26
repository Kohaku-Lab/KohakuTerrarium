"""What the outputs hear of a round and of its answer."""

from copy import deepcopy

from kohakuterrarium.core.controller.controller import Controller
from kohakuterrarium.core.controller.messages import begin_assistant, end_assistant
from kohakuterrarium.llm.message import ImagePart, TextPart, create_message
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.testing.output import OutputRecorder


def _controller() -> Controller:
    controller = Controller(ScriptedLLM(["hello"]))
    controller.output_router = OutputRecorder()
    return controller


async def test_a_request_sent_again_goes_on_with_the_round_it_began():
    controller = _controller()
    heard = controller.output_router.events
    controller.conversation.append("user", "hi")
    await begin_assistant(controller)
    controller.round_begun_at = len(controller.conversation)
    await begin_assistant(controller)
    assert [event.type for event in heard] == ["assistant_round_start"]
    controller.round_begun_at = len(controller.conversation)
    controller.conversation.append("user", "said meanwhile")
    await begin_assistant(controller)
    assert len(heard) == 2


async def test_an_output_gets_the_whole_answer_and_cannot_change_it():
    controller = _controller()
    call = {
        "id": "c1",
        "type": "function",
        "function": {"name": "echo", "arguments": '{"msg": "hi"}'},
    }
    controller.answer = create_message(
        "assistant",
        [TextPart(text="hello"), ImagePart(url="https://example.invalid/a.png")],
        tool_calls=[call],
        extra_fields={"reasoning_content": "think"},
        metadata={"unrelated": "internal-only"},
    )
    original = deepcopy(controller.answer.to_dict())

    await end_assistant(controller)

    [event] = controller.output_router.events
    message = event.payload["message"]
    assert event.type == "assistant_message"
    assert message == original and "metadata" not in message
    assert message["content"][1]["image_url"]["url"] == "https://example.invalid/a.png"
    assert message["tool_calls"] == [call] and message["reasoning_content"] == "think"

    message["content"][0]["text"] = "mutated"
    message["tool_calls"][0]["id"] = "mutated"
    message["reasoning_content"] = "mutated"
    assert controller.answer.to_dict() == original
