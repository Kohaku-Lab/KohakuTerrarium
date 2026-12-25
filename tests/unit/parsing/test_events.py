"""Unit tests for :mod:`kohakuterrarium.parsing.events`."""

from kohakuterrarium.parsing.events import (
    AssistantImageEvent,
    CommandEvent,
    CommandResultEvent,
    OutputCallEvent,
    SubAgentCallEvent,
    TextEvent,
    ToolCallEvent,
)


class TestTextEvent:
    def test_holds_text(self):
        e = TextEvent("hello")
        assert e.text == "hello"

    def test_bool_truthy_with_content(self):
        assert bool(TextEvent("hi")) is True

    def test_bool_falsy_when_empty(self):
        assert bool(TextEvent("")) is False


class TestToolCallEvent:
    def test_defaults(self):
        e = ToolCallEvent("bash")
        assert e.name == "bash"
        assert e.args == {}
        assert e.raw == ""

    def test_args_and_raw(self):
        e = ToolCallEvent("bash", {"command": "ls"}, raw="[/bash]ls[bash/]")
        assert e.args == {"command": "ls"}
        assert e.raw == "[/bash]ls[bash/]"

    def test_repr_includes_name_and_args(self):
        e = ToolCallEvent("bash", {"command": "ls"})
        r = repr(e)
        assert "bash" in r
        assert "command" in r
        # ``raw`` is intentionally NOT in repr to keep it short.
        assert "raw=" not in r

    def test_args_field_is_per_instance(self):
        a = ToolCallEvent("a")
        b = ToolCallEvent("b")
        a.args["x"] = 1
        assert b.args == {}


class TestSubAgentCallEvent:
    def test_defaults(self):
        e = SubAgentCallEvent("agent")
        assert e.name == "agent"
        assert e.args == {}
        assert e.raw == ""

    def test_repr(self):
        e = SubAgentCallEvent("planner", {"task": "x"})
        r = repr(e)
        assert "planner" in r
        assert "task" in r


class TestCommandEvent:
    def test_defaults(self):
        e = CommandEvent("info")
        assert e.command == "info"
        assert e.args == ""
        assert e.raw == ""

    def test_repr(self):
        e = CommandEvent("info", "bash")
        r = repr(e)
        assert "info" in r
        assert "bash" in r


class TestOutputCallEvent:
    def test_defaults(self):
        e = OutputCallEvent("discord")
        assert e.target == "discord"
        assert e.content == ""

    def test_repr_truncates_long_content(self):
        e = OutputCallEvent("tts", content="x" * 200)
        r = repr(e)
        # Repr keeps only first 50 chars + ``...``.
        assert "..." in r
        assert "tts" in r


class TestCommandResultEvent:
    def test_success_default(self):
        e = CommandResultEvent("info", content="ok")
        assert e.command == "info"
        assert e.content == "ok"
        assert e.error is None

    def test_error_path(self):
        e = CommandResultEvent("read", error="not found")
        assert e.error == "not found"
        assert e.content == ""


class TestAssistantImageEvent:
    def test_minimal(self):
        e = AssistantImageEvent(url="/api/sessions/x/artifacts/img.png")
        assert e.url.endswith("img.png")
        assert e.detail == "auto"
        assert e.source_type is None
        assert e.source_name is None
        assert e.revised_prompt is None

    def test_full(self):
        e = AssistantImageEvent(
            url="x",
            detail="high",
            source_type="image_gen",
            source_name="abc.png",
            revised_prompt="a cat",
        )
        assert e.detail == "high"
        assert e.source_type == "image_gen"
        assert e.source_name == "abc.png"
        assert e.revised_prompt == "a cat"
