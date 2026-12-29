"""Every starter of a module does what it says as it is written, before any edit."""

import asyncio
from pathlib import Path

import pytest

from kohakuterrarium.core.loader import ModuleLoader
from kohakuterrarium.modules.plugin.base import PluginBlockError
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.studio.editors.codegen.module_class import class_of_module
from kohakuterrarium.studio.editors.modules_crud import render_module
from kohakuterrarium.studio.editors.starters import (
    STARTER_KINDS,
    UnknownStarterError,
    get_starter,
    list_starters,
)


def _load(tmp_path: Path, kind: str, starter: str, **options):
    """Write a starter's module and instantiate it the way bootstrap does."""
    path = tmp_path / f"{kind}_{starter}.py"
    source = render_module(kind, f"{kind}_{starter}", starter)
    path.write_text(source, encoding="utf-8")
    return ModuleLoader().load_instance(
        str(path), class_of_module(source, kind), options=options
    )


def test_each_kind_offers_its_default_first_and_nothing_unknown():
    for kind in STARTER_KINDS:
        assert list_starters(kind)[0] == get_starter(kind, None)
    with pytest.raises(UnknownStarterError):
        list_starters("widgets")
    with pytest.raises(UnknownStarterError):
        get_starter("tools", "nope")


def test_what_one_module_is_called_does_not_stay_in_its_starter():
    assert "Mine alone." in render_module("tools", "mine", None, "Mine alone.")
    assert "Mine alone." not in render_module("tools", "next", None)


@pytest.mark.parametrize(
    "starter, args, said",
    [
        ("blank", {"text": "hello"}, "hello"),
        ("long_job", {"seconds": -5}, "waited 0s"),
        ("workspace_file", {"path": "notes.txt"}, "notes.txt: 3 lines"),
        ("workspace_file", {"path": "missing.txt"}, None),
        ("web_api", {"url": "file:///x"}, None),
    ],
)
async def test_a_tool_answers_or_says_that_it_cannot(tmp_path, starter, args, said):
    (tmp_path / "notes.txt").write_text("a\nb\nc\n", encoding="utf-8")
    context = ToolContext(agent_name="t", session=None, working_dir=tmp_path)
    result = await _load(tmp_path, "tools", starter).execute(args, context)
    assert result.success is (said is not None)
    assert said is None or result.output == said


async def test_the_plugins_watch_block_and_add(tmp_path):
    watch = _load(tmp_path, "plugins", "blank")
    assert await watch.post_tool_execute("out", tool_name="read") is None
    guard = _load(tmp_path, "plugins", "tool_guard", blocked_tools=["write"])
    with pytest.raises(PluginBlockError):
        await guard.pre_tool_execute({}, tool_name="write")
    assert await guard.pre_tool_execute({}, tool_name="bash") is None
    note = _load(tmp_path, "plugins", "llm_note", note="Be kind.")
    asked = {"role": "user", "content": "hi"}
    sent = await note.pre_llm_call([asked])
    assert sent == [asked, {"role": "system", "content": "Be kind."}]


async def test_the_timer_wakes_with_its_prompt_until_it_is_stopped(tmp_path):
    trigger = _load(tmp_path, "triggers", "blank", prompt="wake", interval=0)
    await trigger.start()
    event = await trigger.wait_for_trigger()
    assert event.type == "timer" and event.content == "wake"
    await trigger.stop()
    assert await trigger.wait_for_trigger() is None


async def test_the_file_trigger_wakes_when_its_file_changes(tmp_path):
    watched = tmp_path / "watched.txt"
    watched.write_text("one", encoding="utf-8")
    trigger = _load(tmp_path, "triggers", "file_change", path=str(watched), poll=0.01)
    await trigger.start()
    waiting = asyncio.create_task(trigger.wait_for_trigger())
    await asyncio.sleep(0.05)
    assert not waiting.done()
    watched.unlink()
    event = await asyncio.wait_for(waiting, 30)
    assert event.type == "file_change" and "watched.txt" in event.content


async def test_the_input_turns_each_appended_line_into_a_message(tmp_path):
    inbox = tmp_path / "inbox.txt"
    inbox.write_text("old line\n", encoding="utf-8")
    module = _load(tmp_path, "inputs", "blank", path=str(inbox), poll=0.01)
    await module.start()
    waiting = asyncio.create_task(module.get_input())
    await asyncio.sleep(0.05)
    assert not waiting.done()
    with inbox.open("a", encoding="utf-8") as f:
        f.write("\nfirst\nsecond\n")
    assert (await asyncio.wait_for(waiting, 30)).content == "first"
    assert (await asyncio.wait_for(module.get_input(), 30)).content == "second"
    await module.stop()


async def test_the_outputs_keep_each_turn_and_send_nothing_without_an_address(tmp_path):
    target = tmp_path / "out" / "log.md"
    module = _load(tmp_path, "outputs", "blank", path=str(target))
    await module.write("one\n")
    await module.write("two")
    assert target.read_text(encoding="utf-8") == "one\n\ntwo\n\n"
    await _load(tmp_path, "outputs", "webhook").write("hello")
