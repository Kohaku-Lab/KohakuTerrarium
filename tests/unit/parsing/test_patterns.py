"""Unit tests for :mod:`kohakuterrarium.parsing.patterns`."""

from kohakuterrarium.parsing.format import BRACKET_FORMAT
from kohakuterrarium.parsing.patterns import (
    DEFAULT_COMMANDS,
    DEFAULT_CONTENT_ARG_MAP,
    DEFAULT_SUBAGENT_TAGS,
    ParserConfig,
    is_command_tag,
    is_output_tag,
    is_subagent_tag,
    is_tool_tag,
)

# ── ParserConfig defaults ─────────────────────────────────────────────


class TestParserConfig:
    def test_defaults(self):
        c = ParserConfig()
        assert c.known_tools == set()
        # ``known_subagents`` defaults to a COPY of ``DEFAULT_SUBAGENT_TAGS``.
        assert c.known_subagents == DEFAULT_SUBAGENT_TAGS
        assert c.known_subagents is not DEFAULT_SUBAGENT_TAGS
        assert c.known_commands == DEFAULT_COMMANDS
        assert c.known_commands is not DEFAULT_COMMANDS
        # Content map copied too.
        assert c.content_arg_map == DEFAULT_CONTENT_ARG_MAP
        assert c.content_arg_map is not DEFAULT_CONTENT_ARG_MAP

    def test_default_format_is_bracket(self):
        c = ParserConfig()
        assert c.tool_format == BRACKET_FORMAT

    def test_each_instance_gets_own_collections(self):
        a = ParserConfig()
        b = ParserConfig()
        a.known_tools.add("bash")
        # Modifying ``a`` MUST NOT bleed into ``b``.
        assert b.known_tools == set()


# ── parse_attributes ──────────────────────────────────────────────────


# ── parse_opening_tag ────────────────────────────────────────────────


# ── parse_closing_tag ────────────────────────────────────────────────


# ── build_tool_args ──────────────────────────────────────────────────


# ── is_tool_tag / is_subagent_tag / is_command_tag ───────────────────


class TestTagClassifiers:
    def test_is_tool_tag_requires_registry(self):
        assert is_tool_tag("bash") is False
        assert is_tool_tag("bash", known_tools={"bash"}) is True

    def test_is_tool_tag_unknown_returns_false(self):
        assert is_tool_tag("ghost", known_tools={"bash"}) is False

    def test_is_subagent_tag_default_set(self):
        # No registry → falls back to DEFAULT_SUBAGENT_TAGS.
        assert is_subagent_tag("agent") is True
        assert is_subagent_tag("not_an_agent") is False

    def test_is_subagent_tag_custom_set(self):
        assert is_subagent_tag("planner", known_subagents={"planner"}) is True
        assert is_subagent_tag("agent", known_subagents={"planner"}) is False

    def test_is_command_tag_default(self):
        for cmd in DEFAULT_COMMANDS:
            assert is_command_tag(cmd) is True
        assert is_command_tag("not_a_command") is False

    def test_is_command_tag_custom(self):
        assert is_command_tag("foo", known_commands={"foo"}) is True
        assert is_command_tag("info", known_commands={"foo"}) is False


# ── is_output_tag ────────────────────────────────────────────────────


class TestIsOutputTag:
    def test_non_output_prefix_returns_false(self):
        assert is_output_tag("bash") == (False, "")

    def test_just_prefix_no_target_rejected(self):
        assert is_output_tag("output_") == (False, "")

    def test_unknown_target_rejected_when_registry_provided(self):
        assert is_output_tag("output_discord", known_outputs={"tts"}) == (False, "")

    def test_known_target_allowed(self):
        assert is_output_tag("output_discord", known_outputs={"discord"}) == (
            True,
            "discord",
        )

    def test_any_target_allowed_when_registry_is_none(self):
        # None registry → permissive; any non-empty target accepted.
        assert is_output_tag("output_discord") == (True, "discord")
