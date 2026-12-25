"""The launcher gives the focus creature an input that ends with it."""

import asyncio
import time

import pytest

pytest.importorskip("kohakutui")

from kohakuterrarium.builtins.inputs.cli import CLIInput  # noqa: E402
from kohakuterrarium.terminal.ktui.input import KtuiInput  # noqa: E402
from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell  # noqa: E402
from kohakuterrarium.terminal.launch.ktui import (  # noqa: E402
    run_engine_with_ktui,
)
from kohakuterrarium.terrarium.engine.engine import Terrarium  # noqa: E402


class TestFocusInput:
    async def test_leaving_does_not_wait_for_the_input(
        self, monkeypatch, tmp_path
    ) -> None:
        """An input still waiting would hold the creature's stop for its whole time limit."""
        config = tmp_path / "solo"
        config.mkdir()
        (config / "config.yaml").write_text(
            "name: solo\nsystem_prompt: test\ninput:\n  type: cli\n"
            "output:\n  type: stdout\n",
            encoding="utf-8",
        )

        async def shown(self, **_) -> None:
            await asyncio.sleep(0.05)

        monkeypatch.setattr(KtuiShell, "run", shown)
        async with Terrarium() as engine:
            creature = await engine.add_creature(str(config), start=False)
            assert isinstance(creature.agent.input, CLIInput)
            await run_engine_with_ktui(engine, creature.creature_id)
            assert isinstance(creature.agent.input, KtuiInput)
            left = time.monotonic()
        assert time.monotonic() - left < 3

    async def test_a_stopped_input_waits_again_after_a_start(self):
        module = KtuiInput()
        await module.start()
        await module.stop()
        assert await asyncio.wait_for(module.get_input(), 10) is None
        await module.start()
        waiting = asyncio.create_task(module.get_input())
        await asyncio.sleep(0.05)
        assert not waiting.done()
        await module.stop()
        assert await asyncio.wait_for(waiting, 10) is None
