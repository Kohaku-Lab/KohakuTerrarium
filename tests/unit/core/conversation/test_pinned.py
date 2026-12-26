"""Unit tests for :mod:`kohakuterrarium.core.conversation.pinned`."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.core.conversation.pinned import (
    PinnedContext,
    state_key,
    sync_with_store,
)
from kohakuterrarium.llm.message import ImagePart, TextPart

PIXEL = "data:image/png;base64,iVBORw0KGgo="


def _wire(messages):
    return [{"role": role, "content": text} for role, text in messages]


class _Store:
    def __init__(self, state=None):
        self.state = dict(state or {})


def _agent(name="bot", store=None):
    return SimpleNamespace(
        config=SimpleNamespace(name=name),
        controller=SimpleNamespace(pinned=PinnedContext()),
        session_store=store,
    )


class TestPinnedContext:
    @pytest.mark.parametrize("before", [[], [("system", "S")]])
    def test_pins_stand_behind_the_system_prompt_in_the_order_they_came(self, before):
        pins = PinnedContext()
        pins.pin("rule", "system", "R")
        pins.pin("b", "user", "second")
        pins.pin("a", "user", "third")
        said = [("user", "hi"), ("assistant", "yo")]
        pinned = [("system", "R"), ("user", "second"), ("user", "third")]
        sent = pins.apply(_wire([*before, *said]))
        assert sent == _wire([*before, *pinned, *said])

    def test_replace_keeps_position_and_unpin_removes(self):
        pins = PinnedContext()
        pins.pin("a", "user", "first")
        pins.pin("b", "user", "second")
        pins.pin("a", "user", "first v2")
        assert [k for k, _ in pins.pinned()] == ["a", "b"]
        assert pins.pinned()[0][1].get_text_content() == "first v2"
        assert pins.unpin("a") is True
        assert pins.unpin("a") is False
        assert [k for k, _ in pins.pinned()] == ["b"]

    @pytest.mark.parametrize("role", ["assistant", "tool", ""])
    def test_rejects_roles_other_than_user_or_system(self, role):
        with pytest.raises(ValueError, match="pin role"):
            PinnedContext().pin("a", role, "x")

    def test_rejects_empty_key(self):
        with pytest.raises(ValueError, match="non-empty"):
            PinnedContext().pin("", "user", "x")

    def test_state_round_trip_keeps_order_and_images(self):
        pins = PinnedContext()
        pins.pin("a", "user", [TextPart(text="look"), ImagePart(url=PIXEL)])
        pins.pin("b", "system", "rule")
        again = PinnedContext()
        again.load_state(pins.to_state())
        assert [k for k, _ in again.pinned()] == ["a", "b"]
        assert again.apply([]) == pins.apply([])

    def test_load_state_skips_malformed_entries(self):
        pins = PinnedContext()
        pins.load_state(
            [
                {"key": "ok", "message": {"role": "user", "content": "x"}},
                {"message": {"role": "user", "content": "no key"}},
                {"key": "bad", "message": {"role": "tool", "content": "x"}},
                "garbage",
            ]
        )
        assert [k for k, _ in pins.pinned()] == ["ok"]


class TestAgentHelpers:

    def test_sync_loads_saved_and_memory_pins_win_by_key(self):
        saved = PinnedContext()
        saved.pin("a", "user", "saved a")
        saved.pin("b", "user", "saved b")
        store = _Store({state_key("bot"): saved.to_state()})
        agent = _agent()
        agent.controller.pinned.pin("b", "user", "fresh b")
        agent.controller.pinned.pin("c", "user", "fresh c")
        sync_with_store(agent, store)
        texts = [m.get_text_content() for _, m in agent.controller.pinned.pinned()]
        assert texts == ["saved a", "fresh b", "fresh c"]
        assert [e["key"] for e in store.state[state_key("bot")]] == ["a", "b", "c"]

    def test_sync_twice_does_not_duplicate(self):
        store = _Store()
        agent = _agent()
        agent.controller.pinned.pin("a", "user", "x")
        sync_with_store(agent, store)
        sync_with_store(agent, store)
        assert len(agent.controller.pinned) == 1
        assert len(store.state[state_key("bot")]) == 1
