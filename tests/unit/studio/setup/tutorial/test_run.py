"""The practice folder and the place in the tutorial."""

import asyncio
import re

import pytest
import yaml

from kohakuterrarium.cli.session_file import resolve_session, session_dir
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.events import create_user_input_event
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.llm.demo.provider import DemoProvider
from kohakuterrarium.llm.demo.script import CHECK_DONE, script
from kohakuterrarium.session import run_state
from kohakuterrarium.studio.sessions.live.restore import restore_live_sessions
from kohakuterrarium.studio.setup import readiness, state
from kohakuterrarium.studio.setup.flow import SetupFlow
from kohakuterrarium.studio.setup.texts import LANGUAGES
from kohakuterrarium.studio.setup.tutorial import practice, run
from kohakuterrarium.studio.setup.tutorial.check import PracticeCheck
from kohakuterrarium.studio.setup.tutorial.lessons import LESSONS
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService


def _model_of(name):
    config = practice.creature_folder(name) / "config.yaml"
    return yaml.safe_load(config.read_text("utf-8")).get("controller", {}).get("llm")


def test_the_practice_files_are_put_back_and_nothing_else_is_touched():
    home = run.begin("zh_TW.UTF-8", demo=True)
    folder, words = practice.practice_folder(), script("zh-TW")
    assert load_agent_config(home).name == "guide"
    (folder / words.list_file).write_text("old", encoding="utf-8")
    (folder / next(iter(words.files))).write_text("changed", encoding="utf-8")
    (folder / "mine.txt").write_text("mine", encoding="utf-8")
    run.begin("zh-TW")
    assert not (folder / words.list_file).exists()
    assert (folder / "mine.txt").read_text("utf-8") == "mine"
    for name, content in words.files.items():
        assert (folder / name).read_text("utf-8") == content
    practice.remove()
    assert not folder.exists() and folder.parent.exists()


@pytest.mark.parametrize("model", ["", "openai/gpt"])
def test_without_a_model_it_is_the_demo(monkeypatch, model):
    monkeypatch.setattr(readiness, "usable_model", lambda: model)
    run.begin("en")
    demo = None if model else "demo/demo-en"
    assert [_model_of(name) for name in ("guide", "reviewer")] == [demo, demo]
    run.begin("en", demo=True)
    assert _model_of("guide") == "demo/demo-en"


@pytest.mark.real_llm_provider
async def test_the_card_names_the_model_as_the_user_selects_it():
    async with Terrarium() as engine:
        lessons = run.Tutorial(LocalTerrariumService(engine))
        await lessons.start("en", demo=True)
        card = run.card(lessons.guide(), "en")
    model, tools, folder, asks = card["lines"]
    assert card["title"] == practice.GUIDE
    assert model == "Model: demo/demo-en"
    assert re.fullmatch(r"Tools: (\w+, ){4}\w+ and \d+ more", tools)
    assert str(practice.practice_folder()) in folder and "Asks" in asks


@pytest.mark.real_llm_provider
async def test_two_presses_at_once_add_one_reviewer(monkeypatch):
    add, both, arrived = run.lifecycle.add_creature, asyncio.Event(), []

    async def together(*args, **kwargs):
        arrived.append(args)
        if len(arrived) == 2:
            both.set()
        await both.wait()
        return await add(*args, **kwargs)

    monkeypatch.setattr(run.lifecycle, "add_creature", together)
    async with Terrarium() as engine:
        lessons = run.Tutorial(LocalTerrariumService(engine))
        await lessons.start("en", demo=True)
        guide = lessons.guide()
        await asyncio.gather(*(lessons.add_reviewer(guide) for _ in range(2)))
        names = sorted(c.name for c in engine.list_creatures())
        assert names == [practice.GUIDE, practice.REVIEWER]


@pytest.mark.real_llm_provider
async def test_the_next_step_counts_while_the_reviewer_speaks(monkeypatch):
    """The user goes on as soon as the reviewer spoke; both messages open one turn."""
    monkeypatch.setattr(DemoProvider, "chunk_seconds", 0)
    words = script("en")
    async with Terrarium() as engine:
        lessons = run.Tutorial(LocalTerrariumService(engine))
        await lessons.start("en", demo=True)
        agent = lessons.guide().agent
        while state.load().lesson != "background":
            run.go_on()
        assert (await lessons.view("en"))["lesson"]["step"] == "check"
        agent.pause()
        found = f"[Channel 'review' from reviewer] {words.parts[4].answers}"
        for said in (found, words.send["check"]):
            agent.post_event(create_user_input_event(said))
        agent.resume()
        async with asyncio.timeout(20):
            while not agent.executor.get_running_jobs():
                await asyncio.sleep(0.01)
        async with asyncio.timeout(20):
            while (await lessons.view("en"))["lesson"]["step"] != "meanwhile":
                await asyncio.sleep(0.01)


@pytest.mark.real_llm_provider
async def test_the_demo_that_was_left_is_named_with_its_command(monkeypatch, tmp_path):
    """The command leads to the demo, not to a later session of another creature."""
    flow, root = SetupFlow(), session_dir()
    assert flow.way_back("en") == ""
    other = tmp_path / "other"
    other.mkdir()
    (other / "config.yaml").write_text(
        "name: other\ncontroller: {llm: demo/demo-en}\n", encoding="utf-8"
    )
    async with Terrarium(session_dir=root) as engine:
        lessons = run.Tutorial(LocalTerrariumService(engine))
        await lessons.start("en", demo=True)
        guide = lessons.guide()
        demo = guide.agent.session_store.path
        await lessons.add_reviewer(guide)
        await engine.add_creature(str(other))
    command = flow.way_back("en").rpartition("kt resume ")[2]
    assert command and resolve_session(command).samefile(demo)
    monkeypatch.setattr(readiness, "usable_model", lambda: "openai/gpt")
    assert flow.way_back("en") == ""


@pytest.mark.real_llm_provider
async def test_the_practice_does_not_come_back_once_there_is_a_real_session(
    monkeypatch, tmp_path
):
    """After a restart it is left out, unless a lesson is open or nothing else exists."""
    root = session_dir()
    (tmp_path / "config.yaml").write_text(
        "name: other\ncontroller: {llm: demo/demo-en}\n", encoding="utf-8"
    )

    async def restarted(boot: str) -> set[str]:
        """What a KT that starts anew makes of the sessions the last one left."""
        monkeypatch.setattr(run_state, "BOOT_ID", boot)
        async with Terrarium(session_dir=root) as engine:
            service = LocalTerrariumService(engine)
            rows = await restore_live_sessions(lambda _dir: service)
            return {row["status"] for row in rows} | {
                creature.name for creature in engine.list_creatures()
            }

    async with Terrarium(session_dir=root) as engine:
        service = LocalTerrariumService(engine)
        await run.Tutorial(service).start("en", demo=True)
    run.leave()
    assert await restarted("second") == {"restored", practice.GUIDE}
    run.begin("en", demo=True)
    async with Terrarium(session_dir=root) as engine:
        await run.lifecycle.start_creature(
            LocalTerrariumService(engine), config_path=str(tmp_path), pwd=str(tmp_path)
        )
    assert await restarted("third") == {"restored", practice.GUIDE, "other"}
    run.leave()
    assert await restarted("fourth") == {"restored", "practice_over", "other"}


def test_lessons_are_skipped_finished_and_left():
    run.begin("en")
    run.finish("creature")
    run.finish("creature")
    assert state.load().lessons_done == ("creature",)
    seen = [state.load().lesson]
    while name := run.go_on():
        seen.append(name)
    assert seen == [item.id for item in LESSONS]
    run.begin("en")
    assert state.load().lessons_done == ()
    run.leave()
    assert state.load().lesson == "" and practice.practice_folder().is_dir()
    with pytest.raises(InvalidRequestError):
        run.finish("nothing")


def test_every_step_has_a_text():
    for texts in LANGUAGES.values():
        for item in LESSONS:
            assert texts[f"lesson.{item.id}.title"] and texts[f"lesson.{item.id}.say"]
            assert all(texts[f"lesson.step.{step.name}"] for step in item.steps)
    assert [message for _, message in run.outline("en")][0] == "What is in this folder?"


async def test_without_a_practice_session_there_is_nothing_to_do():
    async with Terrarium() as engine:
        lessons = run.Tutorial(LocalTerrariumService(engine))
        view = await lessons.view("en")
        assert (view["session_id"], view["lesson"], view["demo"]) == ("", None, False)
        with pytest.raises(NotFoundError):
            await lessons.act("en")


async def test_a_host_that_only_coordinates_has_no_tutorial():
    class Host:
        def connected_nodes(self):
            return []

    lessons = run.Tutorial(Host())
    assert not (await lessons.view("en"))["available"]
    with pytest.raises(InvalidRequestError):
        await lessons.start("en")


async def test_the_long_check_changes_nothing(monkeypatch, tmp_path):
    monkeypatch.setattr(PracticeCheck, "seconds", 0)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "a.txt").write_text("a", encoding="utf-8")
    tool = PracticeCheck()
    assert tool.changes_nothing and tool.supports_background
    result = await tool.execute({}, context=None)
    assert result.output == f"{CHECK_DONE}\na.txt"
