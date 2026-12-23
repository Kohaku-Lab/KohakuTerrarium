"""Unit tests for :mod:`kohakuterrarium.modules.subagent.config`.

Behavior-first: SubAgentConfig.from_dict enum coercion + unknown-field
capture, load_prompt resolution order, to_dict round-trip, SubAgentInfo
derivation + prompt line formatting.
"""

import copy
import dataclasses

import pytest

from kohakuterrarium.modules.subagent.config import (
    ContextUpdateMode,
    OutputTarget,
    SubAgentConfig,
    SubAgentInfo,
)


class TestFromDict:
    def test_minimal_dict_uses_defaults(self):
        cfg = SubAgentConfig.from_dict({"name": "explore"})
        assert cfg.name == "explore"
        assert cfg.stateless is True

    def test_modifying_tools_list_coerced_to_set(self):
        cfg = SubAgentConfig.from_dict(
            {"name": "editor", "modifying_tools": ["write", "edit", "write"]}
        )
        assert cfg.modifying_tools == {"write", "edit"}

    def test_unknown_fields_captured_into_extra(self):
        # Contract: unrecognized keys are not dropped — they land in extra.
        cfg = SubAgentConfig.from_dict({"name": "x", "custom_knob": 7, "another": "v"})
        assert cfg.extra["custom_knob"] == 7
        assert cfg.extra["another"] == "v"

    def test_explicit_extra_merged_with_unknown_fields(self):
        cfg = SubAgentConfig.from_dict({"name": "x", "extra": {"a": 1}, "unknown": 2})
        assert cfg.extra == {"a": 1, "unknown": 2}

    def test_from_dict_does_not_mutate_input(self):
        # Regression guard for B-modules-2 (fixed): from_dict now makes
        # the defensive `data = dict(data)` copy FIRST, before any enum
        # coercion, so the caller's dict is never touched.
        # Contract: from_dict is a constructor, not a mutator — the caller's
        # dict must be untouched.
        data = {"name": "x", "modifying_tools": ["write"], "knob": 1}
        SubAgentConfig.from_dict(data)
        assert data == {"name": "x", "modifying_tools": ["write"], "knob": 1}


class TestLoadPrompt:
    def test_system_prompt_wins_over_the_file_and_the_extra_follows(self, tmp_path):
        (tmp_path / "sys.md").write_text("FROM FILE", encoding="utf-8")
        cfg = SubAgentConfig(name="x", system_prompt="BASE", prompt_file="sys.md")
        assert cfg.load_prompt(tmp_path) == "BASE"
        cfg.extra_prompt = "EXTRA"
        assert cfg.load_prompt(tmp_path) == (
            "BASE\n\n## Additional Instructions\n\nEXTRA"
        )

    def test_prompt_file_loaded_when_no_inline(self, tmp_path):
        (tmp_path / "sys.md").write_text("FROM FILE", encoding="utf-8")
        cfg = SubAgentConfig(name="x", prompt_file="sys.md")
        assert cfg.load_prompt(tmp_path) == "FROM FILE"

    def test_default_prompt_when_nothing_provided(self):
        cfg = SubAgentConfig(name="critic")
        assert cfg.load_prompt(None) == "You are a critic sub-agent."

    def test_extra_prompt_appended_to_base(self):
        cfg = SubAgentConfig(name="x", extra_prompt="be terse")
        prompt = cfg.load_prompt(None)
        assert prompt.startswith("You are a x sub-agent.")
        assert "## Additional Instructions" in prompt
        assert "be terse" in prompt

    def test_extra_prompt_file_appended(self, tmp_path):
        (tmp_path / "extra.md").write_text("extra from file", encoding="utf-8")
        cfg = SubAgentConfig(name="x", extra_prompt_file="extra.md")
        prompt = cfg.load_prompt(tmp_path)
        assert "extra from file" in prompt

    def test_memory_path_injects_path_context(self, tmp_path):
        cfg = SubAgentConfig(name="x", memory_path="mem")
        prompt = cfg.load_prompt(tmp_path)
        assert "## Path Context" in prompt
        assert str(tmp_path / "mem") in prompt

    def test_missing_prompt_file_falls_back_to_default(self, tmp_path):
        # Regression guard for B-modules-3 (fixed): the prompt_file
        # branch now falls back to the base default prompt when the
        # configured file does not exist, instead of yielding ''.
        # Contract: a missing prompt_file must NOT yield an empty system
        # prompt — it should fall back to the base default prompt.
        cfg = SubAgentConfig(name="x", prompt_file="does_not_exist.md")
        assert cfg.load_prompt(tmp_path) == "You are a x sub-agent."


class TestInteractiveSetting:
    @pytest.mark.parametrize(
        "build",
        [
            lambda: SubAgentConfig(
                name="chat",
                interactive=True,
                context_mode=ContextUpdateMode.QUEUE_APPEND,
            ),
            lambda: SubAgentConfig.from_dict(
                {"name": "chat", "interactive": True, "context_mode": "anything"}
            ),
        ],
    )
    def test_one_warning_and_a_normal_config(self, build, caplog):
        cfg = build()
        assert caplog.text.count("sets interactive, which has no effect") == 1
        assert "'chat'" in caplog.text
        assert cfg == SubAgentConfig(name="chat")
        assert cfg.extra == {}
        # Copies of the config do not repeat the warning.
        copy.deepcopy(cfg)
        dataclasses.replace(cfg, max_turns=2)
        SubAgentConfig.from_dict(cfg.to_dict())
        assert caplog.text.count("sets interactive, which has no effect") == 1

    def test_config_modules_that_turn_it_off_stay_silent(self, caplog):
        cfg = SubAgentConfig(
            name="x",
            interactive=False,
            context_mode=ContextUpdateMode.INTERRUPT_RESTART,
        )
        assert caplog.text == ""
        assert not {"interactive", "context_mode"} & set(cfg.to_dict())


class TestReturnAsContextSetting:
    @pytest.mark.parametrize(
        "build",
        [
            lambda: SubAgentConfig(name="scout", return_as_context=True),
            lambda: SubAgentConfig.from_dict(
                {"name": "scout", "return_as_context": True}
            ),
        ],
    )
    def test_true_gives_one_warning_and_a_normal_config(self, build, caplog):
        cfg = build()
        assert cfg == SubAgentConfig(name="scout")
        assert cfg.extra == {}
        assert "return_as_context" not in cfg.to_dict()
        copy.deepcopy(cfg)
        dataclasses.replace(cfg, max_turns=2)
        SubAgentConfig.from_dict(cfg.to_dict())
        text = "'scout' sets return_as_context, which has no effect"
        assert caplog.text.count(text) == 1

    def test_false_stays_silent(self, caplog):
        SubAgentConfig(name="scout", return_as_context=False)
        assert caplog.text == ""


class TestOutputToSetting:
    @pytest.mark.parametrize(
        "build",
        [
            lambda: SubAgentConfig(
                name="voice", output_to=OutputTarget.EXTERNAL, output_module="tts"
            ),
            lambda: SubAgentConfig.from_dict(
                {"name": "voice", "output_to": "anything"}
            ),
            lambda: SubAgentConfig.from_dict({"name": "voice", "output_module": "tts"}),
        ],
    )
    def test_one_warning_and_a_normal_config(self, build, caplog):
        cfg = build()
        assert caplog.text.count("sets output_to or output_module") == 1
        assert "'voice'" in caplog.text
        assert cfg == SubAgentConfig(name="voice")
        assert cfg.extra == {}
        assert not {"output_to", "output_module"} & set(cfg.to_dict())
        # Copies of the config do not repeat the warning.
        copy.deepcopy(cfg)
        dataclasses.replace(cfg, max_turns=2)
        SubAgentConfig.from_dict(cfg.to_dict())
        assert caplog.text.count("sets output_to or output_module") == 1

    def test_a_config_without_it_stays_silent(self, caplog):
        SubAgentConfig.from_dict({"name": "x", "tools": ["read"]})
        assert caplog.text == ""


class TestToDict:
    def test_modifying_tools_set_serialized_as_sorted_list(self):
        cfg = SubAgentConfig(name="x", modifying_tools={"write", "edit"})
        assert cfg.to_dict()["modifying_tools"] == ["edit", "write"]

    def test_round_trip_through_from_dict(self):
        original = SubAgentConfig(
            name="explore",
            tools=["read", "grep"],
            max_turns=5,
        )
        clone = SubAgentConfig.from_dict(original.to_dict())
        assert clone.name == "explore"
        assert clone.tools == ["read", "grep"]
        assert clone.max_turns == 5


class TestSubAgentInfo:
    def test_from_config_copies_identity(self):
        cfg = SubAgentConfig(
            name="explore",
            description="finds code",
            can_modify=True,
        )
        info = SubAgentInfo.from_config(cfg)
        assert info.name == "explore"
        assert info.description == "finds code"
        assert info.can_modify is True

    def test_prompt_line_marks_can_modify(self):
        info = SubAgentInfo(name="editor", description="edits", can_modify=True)
        assert info.to_prompt_line() == "- editor: edits [can modify files]"

    def test_prompt_line_plain_when_neither(self):
        info = SubAgentInfo(name="plan", description="plans")
        assert info.to_prompt_line() == "- plan: plans"
