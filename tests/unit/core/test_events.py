"""Unit tests for :mod:`kohakuterrarium.core.events` (TriggerEvent + factories)."""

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


class TestWithContext:

    def test_merges_kwargs(self):
        a = TriggerEvent(type="x", context={"orig": 1})
        b = a.with_context(extra=2)
        assert b.context == {"orig": 1, "extra": 2}

    def test_kwarg_overrides_existing(self):
        a = TriggerEvent(type="x", context={"k": "old"})
        b = a.with_context(k="new")
        assert b.context == {"k": "new"}

    def test_preserves_other_fields(self):
        a = TriggerEvent(
            type="x",
            content="body",
            timestamp=datetime(2024, 1, 1),
            job_id="j",
            prompt_override="p",
            stackable=False,
        )
        b = a.with_context(x=1)
        assert b.type == "x"
        assert b.content == "body"
        assert b.timestamp == datetime(2024, 1, 1)
        assert b.job_id == "j"
        assert b.prompt_override == "p"
        assert b.stackable is False


class TestCreateUserInputEvent:

    def test_message_source_is_the_users_way_in_or_the_kind_of_event(self):
        assert message_source(create_user_input_event("hi", source="web")) == "web"
        assert message_source(TriggerEvent(type=EventType.USER_INPUT)) == ""
        timer = TriggerEvent(type="timer", context={"source": "web"})
        assert message_source(timer) == "timer"

    def test_multimodal_content_normalised(self):
        e = create_user_input_event([{"type": "text", "text": "hi"}])
        # Should be normalised into list[ContentPart].
        assert isinstance(e.content, list)
        # The first part has a ``text`` attr with the original value.
        assert e.content[0].text == "hi"

    def test_empty_part_list_stays_an_empty_list(self):
        e = create_user_input_event([])
        assert e.content == []
