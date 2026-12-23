"""Unit tests for :mod:`kohakuterrarium.core.controller.context`."""

from kohakuterrarium.core.controller.context import (
    folded_message_notes,
    format_events_for_context,
)
from kohakuterrarium.core.conversation.model_notes import (
    WORKING_NOTE,
    render_model_notes,
)
from kohakuterrarium.core.events import (
    TriggerEvent,
    create_tool_complete_event,
    create_user_input_event,
)
from kohakuterrarium.llm.message import (
    FilePart,
    ImagePart,
    TextPart,
    join_user_contents,
    normalize_content_parts,
)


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


def _folded_view(entries):
    content, _ = join_user_contents(
        [normalize_content_parts(content) for _, content in entries]
    )
    return render_model_notes(content, folded_message_notes(entries))


class TestFoldedMessageNotes:
    def test_working_note_goes_before_the_first_user_message(self):
        entries = [
            (
                create_tool_complete_event(job_id="bash_1", content="early"),
                "[Tool bash_1 completed]\nearly",
            ),
            (create_user_input_event("TASK B"), "TASK B"),
            (
                create_tool_complete_event(job_id="bash_2", content="late"),
                "[Tool bash_2 completed]\nlate",
            ),
        ]
        assert _folded_view(entries) == (
            "[Tool bash_1 completed]\nearly\n\n"
            + WORKING_NOTE
            + "\n\nTASK B\n\n[Tool bash_2 completed]\nlate"
        )

    def test_several_messages_share_one_note_and_stay_blank_line_joined(self):
        entries = [
            (create_user_input_event("TASK B"), "TASK B"),
            (create_user_input_event("TASK C"), "TASK C"),
        ]
        assert folded_message_notes(entries) == [[0, WORKING_NOTE + "\n\n"]]
        view = _folded_view(entries)
        assert view == WORKING_NOTE + "\n\nTASK B\n\nTASK C"
        assert "[User message" not in view

    def test_resume_and_blank_messages_get_no_note(self):
        entries = [
            (
                create_user_input_event("The server restarted.", source="resume"),
                "The server restarted.",
            ),
            (create_user_input_event("   "), "   "),
            (
                create_tool_complete_event(job_id="bash_1", content="out"),
                "[Tool bash_1 completed]\nout",
            ),
        ]
        assert folded_message_notes(entries) == []

    def test_note_goes_after_leading_non_user_entries(self):
        entries = [
            (create_user_input_event("   "), "   "),
            (create_user_input_event("TASK B"), "TASK B"),
        ]
        content, _ = join_user_contents(
            [normalize_content_parts(content) for _, content in entries]
        )
        notes = folded_message_notes(entries)
        assert notes == [[content.index("TASK B"), WORKING_NOTE + "\n\n"]]
        assert _folded_view(entries).endswith(WORKING_NOTE + "\n\nTASK B")

    def test_no_note_without_a_user_message(self):
        entries = [
            (
                create_tool_complete_event(job_id="bash_1", content="one"),
                "[Tool bash_1 completed]\none",
            ),
            (
                TriggerEvent(
                    type="timer", content="", prompt_override="Check the build."
                ),
                "Check the build.",
            ),
        ]
        assert folded_message_notes(entries) == []

    def test_list_and_text_folds_render_the_same_note_spacing(self):
        tool = create_tool_complete_event(job_id="bash_1", content="early")
        user = create_user_input_event("TASK B")
        text_entries = [(tool, "[Tool bash_1 completed]\nearly"), (user, "TASK B")]
        assert _folded_view(text_entries) == (
            "[Tool bash_1 completed]\nearly\n\n" + WORKING_NOTE + "\n\nTASK B"
        )
        parts_entries = [
            (tool, [{"type": "text", "text": "[Tool bash_1 completed]\nearly"}]),
            (user, [{"type": "text", "text": "TASK B"}]),
        ]
        view = _folded_view(parts_entries)
        assert view == [
            {"type": "text", "text": "[Tool bash_1 completed]\nearly"},
            {"type": "text", "text": "\n\n"},
            {"type": "text", "text": WORKING_NOTE + "\n\n"},
            {"type": "text", "text": "TASK B"},
        ]
        assert "".join(part.get("text", "") for part in view) == (
            "[Tool bash_1 completed]\nearly\n\n" + WORKING_NOTE + "\n\nTASK B"
        )

    def test_a_parts_message_gets_the_note_as_its_first_part(self):
        image = ImagePart(url="https://x/a.png")
        entries = [
            (create_user_input_event([image]), [image]),
            (create_user_input_event("TASK C"), "TASK C"),
        ]
        assert folded_message_notes(entries) == [[0, WORKING_NOTE + "\n\n"]]
        view = _folded_view(entries)
        assert view[0] == {"type": "text", "text": WORKING_NOTE + "\n\n"}
        assert view[1] == image.to_dict()
        assert view[3] == {"type": "text", "text": "TASK C"}
