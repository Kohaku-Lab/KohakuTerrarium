"""Unit tests for :mod:`kohakuterrarium.core.events` (TriggerEvent + factories)."""

from dataclasses import replace
from datetime import datetime

import pytest

from kohakuterrarium.core.events import (
    EventType,
    TriggerEvent,
    create_user_input_event,
    message_source,
)
from kohakuterrarium.llm.message import ImagePart, TextPart


class TestTriggerEventConstruction:

    def test_empty_type_raises(self):
        with pytest.raises(ValueError, match="type cannot be empty"):
            TriggerEvent(type="")


class TestGetTextContent:

    def test_image_part_does_not_leak_base64(self):
        parts = [
            TextPart(text="caption"),
            ImagePart(url="data:image/png;base64," + "A" * 200),
        ]
        e = TriggerEvent(type="x", content=parts)
        text = e.get_text_content()
        # The base64 body must NOT appear in the rendered text — the
        # contract is "safe text placeholders for non-text parts".
        assert "A" * 100 not in text
        assert "caption" in text


def test_with_context_changes_the_context_of_a_copy_and_nothing_else():
    event = TriggerEvent(
        type="x",
        content="body",
        context={"kept": 1, "k": "old"},
        timestamp=datetime(2024, 1, 1),
        job_id="j",
        prompt_override="p",
        stackable=False,
    )
    changed = event.with_context(k="new", extra=2)
    context = {"kept": 1, "k": "new", "extra": 2}
    assert changed == replace(event, context=context)
    assert event.context == {"kept": 1, "k": "old"}


def test_message_source_is_the_users_way_in_or_the_kind_of_event():
    assert message_source(create_user_input_event("hi", source="web")) == "web"
    assert message_source(TriggerEvent(type=EventType.USER_INPUT)) == ""
    timer = TriggerEvent(type="timer", context={"source": "web"})
    assert message_source(timer) == "timer"


def test_the_parts_of_a_message_from_outside_become_parts():
    event = create_user_input_event([{"type": "text", "text": "hi"}])
    assert event.content == [TextPart(text="hi")]
