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
from kohakuterrarium.core.events import (
    create_creature_output_event,
    create_error_event,
    create_tool_complete_event,
)


class TestTriggerEventConstruction:

    def test_empty_type_raises(self):
        with pytest.raises(ValueError, match="type cannot be empty"):
            TriggerEvent(type="")


class TestEventTypeConstants:

    @pytest.mark.parametrize(
        "name,value",
        [
            ("USER_INPUT", "user_input"),
            ("IDLE", "idle"),
            ("TIMER", "timer"),
            ("CONTEXT_UPDATE", "context_update"),
            ("TOOL_COMPLETE", "tool_complete"),
            ("SUBAGENT_OUTPUT", "subagent_output"),
            ("CHANNEL_MESSAGE", "channel_message"),
            ("CREATURE_OUTPUT", "creature_output"),
            ("MONITOR", "monitor"),
            ("ERROR", "error"),
            ("STARTUP", "startup"),
            ("SHUTDOWN", "shutdown"),
        ],
    )
    def test_constants_match_wire_values(self, name, value):
        assert getattr(EventType, name) == value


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

    def test_returns_new_event_not_self(self):
        a = TriggerEvent(type="x", context={"orig": 1})
        b = a.with_context(extra=2)
        assert b is not a
        assert a.context == {"orig": 1}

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


class TestCreateToolCompleteEvent:

    def test_exit_code_recorded(self):
        e = create_tool_complete_event("j", content="x", exit_code=0)
        assert e.context["exit_code"] == 0

    def test_error_recorded(self):
        e = create_tool_complete_event("j", content="", error="boom")
        assert e.context["error"] == "boom"


class TestCreateCreatureOutputEvent:

    def test_metadata_only_ping(self):
        e = create_creature_output_event(
            source="a", target="b", content="", with_content=False
        )
        assert e.context["with_content"] is False

    def test_source_event_type_and_turn_recorded(self):
        e = create_creature_output_event(
            source="a",
            target="b",
            content="x",
            source_event_type="user_input",
            turn_index=5,
        )
        assert e.context["source_event_type"] == "user_input"
        assert e.context["turn_index"] == 5


class TestCreateErrorEvent:

    def test_minimal(self):
        e = create_error_event("ToolFailure", "boom")
        assert e.type == EventType.ERROR
        assert e.content == "boom"
        assert e.context["error_type"] == "ToolFailure"
        # Errors are NOT stackable.
        assert e.stackable is False
