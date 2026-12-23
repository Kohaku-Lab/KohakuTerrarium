"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.pages.work.goals` on a real engine."""

from types import SimpleNamespace

from kohakuterrarium.builtins.ktui.pages.work.goals import USER, Goals, _history
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM


async def _shell(engine, tmp_path, answers):
    cfg = AgentConfig(
        name="coder",
        model="gpt-4",
        provider="openai",
        api_key_env="",
        system_prompt="test",
        agent_path=tmp_path,
        input=InputConfig(type="none"),
        output=OutputConfig(type="stdout"),
    )
    agent = Agent(cfg, llm=ScriptedLLM(["ok"] * 9))
    creature = Creature(creature_id="coder", name="coder", agent=agent)
    await engine.add_creature(creature)
    notices: list[tuple[str, str]] = []

    async def ask(title, fields):
        return {"objective": answers.pop(0)}

    shell = SimpleNamespace(
        engine=engine,
        entries={
            "coder": SimpleNamespace(
                view=SimpleNamespace(name="coder"), creature=creature
            )
        },
        forms=SimpleNamespace(ask=ask),
        app=SimpleNamespace(notify=lambda text, tone: notices.append((text, tone))),
    )
    return shell, notices


async def test_a_goal_is_made_edited_paused_and_resumed(tmp_path):
    async with Terrarium() as engine:
        answers = ["p99 under 20 ms", "p99 under 10 ms"]
        shell, notices = await _shell(engine, tmp_path, answers)
        goals = Goals(shell)
        await goals.create("coder")
        views = await goals.service.list_drives(
            graph_id=shell.entries["coder"].creature.graph_id, **USER
        )
        record = views[0].record
        assert record.title == "p99 under 20 ms"

        async def now():
            return (await goals.service.get_drive(record.drive_id, **USER)).record

        await goals.act(record.drive_id, "pause_resume")
        assert (await now()).status.value == "paused"
        await goals.act(record.drive_id, "edit")
        edited = await now()
        assert edited.title == edited.spec["objective"] == "p99 under 10 ms"
        assert edited.spec["autonomy"] == record.spec["autonomy"], "the rest is kept"
        await goals.act(record.drive_id, "pause_resume")
        assert (await now()).status.value == "active"

        await goals.act(record.drive_id, "cancel")
        assert (await now()).status.value == "cancelled"
        await goals.act(record.drive_id, "pause_resume")
        assert (await now()).status.value == "active", "a cancelled one starts again"
        audit = await goals.service.list_drive_audit(record.drive_id, **USER)
        assert [line.split("  ", 1)[1] for line in _history(audit, {})][-2:] == [
            "active → cancelled · the user",
            "cancelled → active · the user",
        ]
