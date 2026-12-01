"""``external/types.py``: interface vocabulary and declaration checks."""

import pytest

from kohakuterrarium.external.assembly import ExternalCreature
from kohakuterrarium.external.types import (
    INTERFACES,
    HookDecision,
    check_interfaces,
)


class TestVocabulary:
    def test_fixed_names(self):
        assert INTERFACES == {
            "converse",
            "system_prompt",
            "tools",
            "subagents",
            "triggers",
            "steer",
            "plugin_hooks",
            "approvals",
            "interrupt",
            "resume",
            "model",
            "usage",
            "activity",
            "thoughts",
            "images",
            "compaction",
            "history_edit",
        }

    def test_hook_decision_allowed_only_unless_denied(self):
        assert HookDecision("allow").allowed
        assert HookDecision("modify", {"a": 1}).allowed
        assert not HookDecision("deny", message="no").allowed


class TestDeclarationChecks:
    def test_unknown_interface_rejected_at_class_creation(self):
        with pytest.raises(TypeError, match="unknown interfaces"):

            class Bad(ExternalCreature):
                interfaces = frozenset({"converse", "telepathy"})

    def test_converse_is_required(self):
        with pytest.raises(TypeError, match="converse"):

            class Bad(ExternalCreature):
                interfaces = frozenset({"tools"})

    @pytest.mark.parametrize(
        "interface, hook",
        [
            ("steer", "steer"),
            ("interrupt", "interrupt_turn"),
            ("resume", "harness_state"),
            ("model", "set_model"),
            ("history_edit", "regenerate_last_response"),
        ],
    )
    def test_declared_interface_needs_its_hook(self, interface, hook):
        with pytest.raises(TypeError, match=hook):

            class Bad(ExternalCreature):
                interfaces = frozenset({"converse", interface})

    def test_declared_hooks_satisfy_the_check(self):
        class Good(ExternalCreature):
            interfaces = {"converse", "steer", "interrupt"}

            async def steer(self, inputs):
                return None

            async def interrupt_turn(self):
                return None

        assert Good.interfaces == frozenset({"converse", "steer", "interrupt"})

    def test_sink_interfaces_need_no_hook(self):
        check_interfaces(
            ExternalCreature,
            frozenset({"converse", "usage", "thoughts", "activity", "images"}),
        )
