"""The plugin that compacts right after the answer to a large request."""

import types

import pytest

from kohakuterrarium.builtins.plugins.compact.auto import AutoCompactPlugin
from kohakuterrarium.core.compact.config import CompactConfig
from kohakuterrarium.core.compact.manager import CompactManager
from kohakuterrarium.core.compact.window import note_request, record_prompt_usage
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.testing.llm import ScriptedLLM


@pytest.mark.parametrize("tokens,compacted", [(900, 1), (10, 0)])
async def test_only_a_large_request_is_followed_by_a_compaction(tokens, compacted):
    conversation = Conversation()
    conversation.append("system", "sys")
    for index in range(10):
        conversation.append("user", f"u{index}")
        conversation.append("assistant", f"a{index}")
    manager = CompactManager(CompactConfig(max_tokens=1000))
    host = types.SimpleNamespace(conversation=conversation)
    llm = ScriptedLLM(["S"])
    manager._controller, manager._llm = host, llm
    plugin = AutoCompactPlugin()
    agent = types.SimpleNamespace(compact_manager=manager)
    await plugin.on_load(PluginContext(_host_agent=agent))
    note_request(host)
    reply, usage = conversation.get_last_message(), {"prompt_tokens": tokens}
    record_prompt_usage(host, reply, usage)

    await plugin.post_llm_call([], "", usage)
    await manager.wait_for_current()
    assert llm.call_count == compacted
