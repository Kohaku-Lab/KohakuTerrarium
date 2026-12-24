"""The plugin that compacts after a model call instead of at the end of the turn."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.plugins.compact.auto import AutoCompactPlugin
from kohakuterrarium.modules.plugin.base import PluginContext


@pytest.mark.parametrize("used, compacted", [(900, ["now"]), (10, [])])
async def test_a_full_context_is_compacted_after_the_call(used, compacted):
    done = []
    manager = SimpleNamespace(
        should_compact=lambda tokens: tokens > 500,
        trigger_compact=lambda: done.append("now"),
    )
    plugin = AutoCompactPlugin()
    await plugin.on_load(
        PluginContext(_host_agent=SimpleNamespace(compact_manager=manager))
    )
    await plugin.post_llm_call([], "", {"prompt_tokens": used})
    assert done == compacted
