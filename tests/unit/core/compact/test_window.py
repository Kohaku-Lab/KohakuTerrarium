"""Unit tests for :mod:`kohakuterrarium.core.compact.window` and the fit it drives."""

import asyncio
import types

import pytest

from kohakuterrarium.core.compact.manager import CompactConfig, CompactManager
from kohakuterrarium.core.compact.window import (
    context_head,
    record_prompt_usage,
    request_tokens,
)
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.conversation.elide import estimate_messages_tokens
from kohakuterrarium.core.conversation.pinned import PinnedContext


class _Summarizer:
    def __init__(self, reply="S", gate=None):
        self.calls = 0
        self.reply = reply
        self.gate = gate

    async def chat(self, messages, **kwargs):
        self.calls += 1
        if self.gate is not None:
            await self.gate.wait()
        yield self.reply


def _host(turns=6, chars=3500):
    conv = Conversation()
    conv.append("system", "sys")
    for index in range(turns):
        conv.append("user", f"u{index} " + "x" * chars)
        conv.append("assistant", f"a{index}")
    return types.SimpleNamespace(conversation=conv)


def _manager(host, llm, **config):
    config = {"max_tokens": 4000, "target": 0.5, "keep_recent_turns": 2, **config}
    manager = CompactManager(CompactConfig(**config))
    manager._controller = host
    manager._llm = llm
    return manager


def _measure(host, tokens):
    conv = host.conversation
    record_prompt_usage(
        host, context_head(conv), conv.get_last_message(), {"prompt_tokens": tokens}
    )


class TestRequestTokens:
    def test_measured_prompt_replaces_the_estimate_and_grows_with_the_tail(self):
        host = _host()
        _measure(host, 700)
        measured = request_tokens(host)
        assert 700 <= measured < 710
        host.conversation.append("user", "y" * 3500)
        assert request_tokens(host) - measured == 1000

    def test_missing_usage_keeps_the_last_measurement(self):
        host = _host()
        _measure(host, 700)
        host.conversation.append("assistant", "later")
        record_prompt_usage(host, None, host.conversation.get_last_message(), {})
        assert 700 <= request_tokens(host) < 710

    @pytest.mark.parametrize("change", ["head", "reply"])
    def test_a_rewritten_history_is_estimated(self, change):
        host = _host()
        _measure(host, 50)
        conv = host.conversation
        if change == "head":
            conv._messages.pop(1)
        else:
            conv._messages.pop()
        assert request_tokens(host) == estimate_messages_tokens(conv.get_messages())
        assert request_tokens(host) > 4000

    def test_pins_count_towards_an_estimate(self):
        host = _host()
        bare = request_tokens(host)
        host.pinned = PinnedContext()
        host.pinned.pin("k", "user", "p" * 3500)
        assert request_tokens(host) >= bare + 1000


class TestEnsureFits:
    async def test_oversized_history_is_compacted_and_keeps_the_ends(self):
        host = _host()
        host.conversation.append("user", "newest question")
        llm = _Summarizer()
        await _manager(host, llm).ensure_fits()
        messages = host.conversation.get_messages()
        assert request_tokens(host) <= 4000
        assert messages[0].content == "sys"
        assert messages[-1].content == "newest question"
        assert llm.calls == 1

    async def test_measured_request_within_the_window_is_left_alone(self):
        # The estimate alone reads this history as over the window.
        host = _host()
        _measure(host, 3000)
        before = host.conversation.get_messages()
        llm = _Summarizer()
        await _manager(host, llm).ensure_fits()
        assert host.conversation.get_messages() == before
        assert llm.calls == 0

    async def test_disabled_compaction_is_respected(self):
        host, llm = _host(), _Summarizer()
        await _manager(host, llm, enabled=False).ensure_fits()
        assert llm.calls == 0
        assert len(host.conversation) == 13

    async def test_running_compaction_is_joined(self):
        gate = asyncio.Event()
        host, llm = _host(), _Summarizer(gate=gate)
        manager = _manager(host, llm)
        assert manager.trigger_compact()
        fit = asyncio.create_task(manager.ensure_fits())
        await asyncio.sleep(0.01)
        assert not fit.done()
        gate.set()
        await fit
        assert llm.calls == 1
        assert request_tokens(host) <= 4000

    async def test_message_larger_than_the_window_is_sent_without_summarizing(self):
        host, llm = _host(turns=3), _Summarizer()
        host.conversation.append("user", "z" * 35_000)
        await _manager(host, llm).ensure_fits()
        assert host.conversation.get_last_message().content == "z" * 35_000
        assert llm.calls == 0

    async def test_failed_fit_waits_for_the_cooldown(self):
        host, llm = _host(), _Summarizer(reply="")
        manager = _manager(host, llm, cooldown_seconds=60)
        await manager.ensure_fits()
        await manager.ensure_fits()
        assert len(host.conversation) == 13
        assert llm.calls == 1

    async def test_usage_of_a_replaced_history_does_not_disable_the_target(self):
        host = _host()
        host._last_usage = {"prompt_tokens": 1_000_000}
        await _manager(host, _Summarizer(), keep_recent_turns=5).ensure_fits()
        assert request_tokens(host) <= 4000
