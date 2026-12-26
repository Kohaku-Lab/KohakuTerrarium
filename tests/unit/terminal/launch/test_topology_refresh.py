"""The side of the full-screen terminal follows the graph and says what each creature is."""

import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium import Terrarium
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.terminal.launch import tabs
from kohakuterrarium.terminal.textual.app import _safe_id
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.terminal.full_terminal import full_terminal, words
from tests.helpers.waiting import wait_until


@pytest.mark.parametrize("model", ["provider/model", ""])
async def test_a_tab_says_the_config_of_its_creature_also_without_a_model(model):
    creature = SimpleNamespace(
        creature_id="worker",
        name="warm-ember",
        config_name="swe",
        config_ref="@kt-biome/creatures/swe",
        agent=SimpleNamespace(llm_identifier=lambda: model),
    )
    async with full_terminal("focus", "worker") as screen:
        tabs._seed_tab_models(screen.session, [creature])
        screen.app.query_one("#chat-tabs").active = f"tab-{_safe_id('worker')}"
        panel = screen.app.query_one("#session-panel")
        config = "config: swe (@kt-biome/creatures/swe)"
        await wait_until(lambda: config in words(panel), timeout=10, what=config)
        assert ("model: provider/model" in words(panel)) is bool(model)


async def test_after_a_merge_the_side_is_about_the_new_graph():
    async with Terrarium() as engine, full_terminal("focus") as screen:
        for name in ("other", "focus"):
            await engine.add_creature(
                AgentConfig(name=name),
                creature_id=name,
                llm=ScriptedLLM([]),
                io="headless",
            )
        session, routed = screen.session, {"focus"}
        following = asyncio.create_task(
            tabs._refresh_tui_on_topology_change(
                engine, session, "focus", set(), routed
            )
        )
        await asyncio.sleep(0)
        await engine.connect("other", "focus", channel="talk")
        panel = screen.app.query_one("#terrarium-panel")
        await wait_until(
            lambda: all(name in words(panel) for name in ("other", "talk")),
            timeout=10,
            what="the other creature and the channel",
        )
        assert "focus" not in words(panel)
        assert screen.app.query(f"#chat-{_safe_id('other')}")
        following.cancel()
        await following
