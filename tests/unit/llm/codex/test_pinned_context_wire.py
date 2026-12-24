"""A pinned message stands beside the first one of the user, and both are sent."""

from kohakuterrarium.core.conversation.pinned import PinnedContext
from kohakuterrarium.llm.anthropic.format import prepare_messages
from kohakuterrarium.llm.codex.format import to_responses_input
from kohakuterrarium.llm.message import ImagePart, TextPart

URL = "data:image/png;base64,QUJD"


def test_the_formats_that_rebuild_messages_keep_two_of_the_user_in_a_row():
    pins = PinnedContext()
    pins.pin("persona", "user", [TextPart(text="PINNED"), ImagePart(url=URL)])
    system = {"role": "system", "content": "SYSTEM"}
    messages = pins.apply([system, {"role": "user", "content": "hello"}])
    source = {"type": "base64", "media_type": "image/png", "data": "QUJD"}
    pinned = [{"type": "text", "text": "PINNED"}, {"type": "image", "source": source}]
    assert prepare_messages(messages) == (
        "SYSTEM",
        [{"role": "user", "content": pinned}, {"role": "user", "content": "hello"}],
    )
    [_system, first, second] = to_responses_input(messages)
    assert [part["type"] for part in first["content"]] == ["input_text", "input_image"]
    assert second["content"] == [{"type": "input_text", "text": "hello"}]
