"""Unit tests for :mod:`kohakuterrarium.core.controller.context`."""

from kohakuterrarium.core.controller.context import (
    format_events_for_context,
    message_slips,
)
from kohakuterrarium.core.conversation.slips import render_slips
from kohakuterrarium.core.events import (
    TriggerEvent,
    create_tool_complete_event,
    create_user_input_event,
)
from kohakuterrarium.core.slips.model import Slip
from kohakuterrarium.llm.message import FilePart, ImagePart, TextPart


def test_user_event_keeps_original_part_order():
    image = ImagePart(url="https://x/a.png", detail="high")
    mid = TextPart(text="caption")
    attached = FilePart(
        name="notes.bin",
        mime="application/octet-stream",
        data_base64="AQID",
        encoding="base64",
        is_inline=True,
    )
    trailing = TextPart(text="after")
    out = format_events_for_context(
        [create_user_input_event([image, mid, attached, trailing])]
    )
    assert [type(p) for p in out] == [ImagePart, TextPart, FilePart, TextPart]
    assert out[0] is image
    assert out[1].text == "caption"
    assert out[2].name == "notes.bin"
    assert out[2].data_base64 == "AQID"
    assert out[3].text == "after"


def test_plain_text_batch_keeps_double_newline_separator():
    out = format_events_for_context(
        [create_user_input_event("alpha"), create_user_input_event("beta")]
    )
    assert out == "alpha\n\nbeta"


def test_text_only_user_parts_keep_boundaries_and_empty_parts():
    parts = [TextPart(text="hello"), TextPart(text=""), TextPart(text="there")]
    out = format_events_for_context([create_user_input_event(parts)])
    assert out == parts
    assert [part.text for part in out] == ["hello", "", "there"]


def test_tool_feedback_keeps_label_and_structured_parts():
    image = ImagePart(url="https://x/tool.png")
    attached = FilePart(name="result.txt", content="payload", mime="text/plain")
    out = format_events_for_context(
        [
            create_tool_complete_event(
                job_id="bash_x",
                content=[TextPart(text="tool output"), image, attached],
            )
        ]
    )
    assert isinstance(out, list)
    text = "\n".join(part.text for part in out if isinstance(part, TextPart))
    assert text.startswith("[Tool bash_x completed]")
    assert "tool output" in text
    assert any(isinstance(part, ImagePart) and part.url == image.url for part in out)
    assert any(isinstance(part, FilePart) and part.name == "result.txt" for part in out)


def test_prompt_override_keeps_structured_parts():
    image = ImagePart(url="https://x/trig.png")
    out = format_events_for_context(
        [
            TriggerEvent(
                type="custom_trigger",
                content=[TextPart(text="body"), image],
                prompt_override="rendered prompt",
            )
        ]
    )
    assert isinstance(out, list)
    text = "\n".join(part.text for part in out if isinstance(part, TextPart))
    assert "rendered prompt" in text
    assert any(isinstance(part, ImagePart) for part in out)


class TestMessageSlips:
    def _events(self, *contents):
        events = [create_user_input_event(content) for content in contents]
        events.insert(1, create_tool_complete_event(job_id="bash_1", content="out"))
        for number, event in enumerate(events):
            if event.type == "user_input":
                event.slip = Slip(f"<{number}>", "t")
        return events

    def test_each_slip_stands_before_its_own_message(self):
        events = self._events("A", "", "C")
        content = "[jobs] none\n\n" + format_events_for_context(events)
        assert render_slips(content, message_slips(events, content)) == (
            "[jobs] none\n\n<0>\n\nA\n\n[Tool bash_1 completed]\nout\n\n"
            "<2>\n\n\n\n<3>\n\nC"
        )

    def test_parts_are_counted_like_the_message_holds_them(self):
        image = ImagePart(url="https://x/a.png")
        events = self._events([TextPart(text="A"), image], "C")
        content = [TextPart(text="[jobs] none"), *format_events_for_context(events)]
        seen = render_slips(content, message_slips(events, content))
        assert [p["text"] if isinstance(p, dict) else p for p in seen] == [
            content[0],
            "<0>\n\n",
            content[1],
            image,
            content[3],
            "<2>\n\n",
            content[4],
        ]

    def test_events_without_slips_give_none(self):
        events = [create_user_input_event("A")]
        assert message_slips(events, "A") == []
