"""Everything under ``examples/`` loads, and answers a scripted model when it is run."""

import ast
import asyncio
import importlib
import io
import itertools
import json
import runpy
import shutil
import sys
import textwrap
import time
import types
from importlib.util import find_spec
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from kohakuterrarium import Agent, validate
from kohakuterrarium.api.node import make_node
from kohakuterrarium.bootstrap.plugins import init_plugins
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.loader import ModuleLoader
from kohakuterrarium.laboratory._internal.door import Door
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport
from kohakuterrarium.llm.base import NativeToolCall
from kohakuterrarium.machines.node.parts import NodeParts
from kohakuterrarium.modules.output.event import UIReply
from kohakuterrarium.packages.locations import write_link
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium import EventFilter, EventKind, Terrarium
from kohakuterrarium.terrarium.spawn.answer import UNANSWERED
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.testing.llm_seam import install_llm_seam

from tests.helpers.machines.lab_sockets import join
from tests.helpers.machines.two_workers import read_by
from tests.helpers.waiting import wait_until

EXAMPLES = Path(__file__).resolve().parents[3] / "examples"
CREATURES = sorted(path.parent for path in EXAMPLES.rglob("config.yaml"))
RECIPES = sorted(path.parent for path in EXAMPLES.rglob("terrarium.yaml"))

SCRIPTS = sorted((EXAMPLES / "code").glob("*.py"))
# It runs only as a bot of Discord.
BOT = "discord_adventure_bot"
# It serves until it is stopped.
SERVICE = "team_web_service"

# The creatures kt-biome ships; a base_config naming any other one is an error.
BIOME_CREATURES = ("general", "researcher", "swe")
BIOME_TOOLS = ("bash", "read", "write", "multi_edit", "glob", "grep", "info", "ask")


# In place of kt-biome's team: one creature that takes tasks and reports results.
TEAM = """
terrarium:
  name: swe_team
  creatures:
    - name: coder
      system_prompt: You write code.
      channels: {listen: [tasks], can_send: [results]}
  channels:
    tasks: {}
    results: {}
"""


class _Model(ScriptedLLM):
    """A scripted model whose answer may be a call: ``call:<tool> <JSON arguments>``."""

    last_tool_calls: list = []

    async def chat(self, messages, **kwargs):
        self.last_tool_calls = []
        answer = "".join([part async for part in super().chat(messages, **kwargs)])
        if answer.startswith("call:"):
            name, _, arguments = answer.removeprefix("call:").partition(" ")
            call = NativeToolCall(f"call-{self.call_count}", name, arguments)
            self.last_tool_calls = [call]
        else:
            yield answer


class _Member(_Model):
    """One of a team: its next answer depends on all it got since the last one, results too."""

    @staticmethod
    def _last_user(messages):
        new = itertools.takewhile(
            lambda message: message["role"] != "assistant", reversed(messages)
        )
        return "\n".join(str(message.get("content")) for message in new)


def _model(*answers, kind: type[_Model] = _Model) -> _Model:
    """Answers in order; a pair is given to the message with its first part in it."""
    return kind(
        [
            (
                answer
                if isinstance(answer, str)
                else ScriptEntry(answer[1], match=answer[0])
            )
            for answer in answers
        ]
    )


def _say(channel: str, message: str) -> str:
    return f"call:send_channel {json.dumps({'channel': channel, 'message': message})}"


def _name(folder: Path) -> str:
    return folder.relative_to(EXAMPLES).as_posix()


class _AnyAttribute(type):
    """Class whose unknown attributes are further classes of the same kind."""

    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _AnyAttribute(name, (), {})


def _library_stub(name: str) -> types.ModuleType:
    """A module that offers any class name, for a library the tests lack."""
    module = types.ModuleType(name)

    def lookup(attribute):
        if attribute.startswith("__"):
            raise AttributeError(attribute)
        return _AnyAttribute(attribute, (), {})

    module.__getattr__ = lookup
    return module


@pytest.fixture(autouse=True)
def example_requirements(tmp_path, monkeypatch):
    """Install a stand-in kt-biome, the Live2D package and a discord module."""
    config_dir = tmp_path / "config"
    (config_dir / "packages").mkdir(parents=True)
    monkeypatch.setenv("KT_CONFIG_DIR", str(config_dir))
    monkeypatch.setattr(sys, "path", list(sys.path))

    biome = tmp_path / "kt-biome"
    for creature in BIOME_CREATURES:
        folder = biome / "creatures" / creature
        folder.mkdir(parents=True)
        tools = [{"name": tool, "type": "builtin"} for tool in BIOME_TOOLS]
        config = {"name": creature, "system_prompt": creature, "tools": tools}
        (folder / "config.yaml").write_text(yaml.safe_dump(config), "utf-8")
    (biome / "kohaku.yaml").write_text("name: kt-biome\nversion: 0.0.0\n", "utf-8")
    (biome / "terrariums" / "swe_team").mkdir(parents=True)
    (biome / "terrariums" / "swe_team" / "terrarium.yaml").write_text(TEAM, "utf-8")
    write_link("kt-biome", biome)
    write_link("live2d-pet-demo", EXAMPLES / "packages" / "live2d_pet")

    if find_spec("discord") is None:
        monkeypatch.setitem(sys.modules, "discord", _library_stub("discord"))


def _assert_parts_exist(config) -> None:
    """Every prompt file and custom input/output class a config names is there."""
    folder = Path(config.agent_path)
    for item in config.subagents:
        named = (item.options.get(key) for key in ("prompt_file", "extra_prompt_file"))
        for prompt in filter(None, named):
            assert (folder / prompt).is_file(), f"{item.name}: no {prompt}"

    modules = [config.input, config.output, *config.output.named_outputs.values()]
    for module in modules:
        if module.type != "custom":
            continue
        tree = ast.parse((folder / module.module).read_text("utf-8"))
        offered = {node.name for node in tree.body if isinstance(node, ast.ClassDef)}
        for node in tree.body:
            if isinstance(node, ast.ImportFrom):
                offered |= {alias.asname or alias.name for alias in node.names}
        assert module.class_name in offered, f"no {module.class_name}"


def test_examples_are_found():
    names = {_name(folder) for folder in CREATURES + RECIPES}
    assert {
        "agent-apps/planner_agent",
        "packages/live2d_pet/creatures/companion",
        "terrariums/code_review_team",
        "terrariums/code_review_team/creatures/reviewer",
    } <= names


@pytest.mark.parametrize("folder", CREATURES, ids=_name)
async def test_a_creature_has_everything_it_names_and_answers(folder):
    report = validate.creature(folder, llm_binding=ScriptedLLM(["ok"]))

    config = load_agent_config(folder)
    assert {item.name for item in config.tools} <= set(report.tools)
    # An unknown builtin sub-agent is skipped, not raised, by the loader.
    assert {item.name for item in config.subagents} <= set(report.subagents)
    # A sub-agent only gets the tools its parent has.
    for item in config.subagents:
        if item.type == "custom":
            assert set(item.tools) <= set(report.tools), item.name
    _assert_parts_exist(config)

    async with Terrarium() as engine:
        creature = await engine.add_creature(
            folder, llm=_model("Hello."), io="headless"
        )
        assert (await creature.run("Hi", timeout=30)).text == "Hello."


@pytest.mark.parametrize("folder", RECIPES, ids=_name)
async def test_a_recipe_has_every_member_and_they_answer(folder):
    config = validate.terrarium_config(folder)
    async with Terrarium() as engine:
        graph = await engine.apply_recipe(folder, llm=_model("Hello."), io="headless")
        members = [engine.get_creature(cid) for cid in graph.creature_ids]

        expected = len(config.creatures) + (config.root is not None)
        assert len(members) == expected
        for member in members:
            named = {item.name for item in member.agent.config.subagents}
            assert named <= set(member.agent.subagent_manager.list_subagents())
        privileged = [member for member in members if member.is_privileged]
        assert len(privileged) == (config.root is not None)
        for member in members:
            assert (await member.run("Hi", timeout=30)).text == "Hello."


def _call(tool: str, **arguments) -> str:
    return f"call:{tool} {json.dumps(arguments)}"


async def test_a_living_graph_has_a_team_for_the_job_and_none_after_it(monkeypatch):
    """root spawns two, a wire carries the work, the last one reports to root."""
    base = "@kt-biome/creatures/general"
    answers = [
        ("moss", _call("group_add_node", config_path=base, name="writer")),
        ('"name": "writer"', _call("group_add_node", config_path=base, name="checker")),
        (
            '"name": "checker"',
            _call("group_wire", action="add", **{"from": "writer", "to": "checker"}),
        ),
        ("edge_id", _call("group_send", to="writer", message="Start.")),
        ("Start.", "Moss drinks with its leaves."),
        ("It is right.", _call("group_remove_node", creature_id="writer")),
        (UNANSWERED, "I wait for the checker."),
        ("with its leaves", _call("group_send", to="root", message="It is right.")),
        ('"removed"', _call("group_remove_node", creature_id="checker")),
        ('"removed"', "It is ready."),
        "OK.",
    ]
    install_llm_seam(monkeypatch, lambda: _model(*answers, kind=_Member))
    async with Terrarium() as engine:
        await engine.apply_recipe(
            EXAMPLES / "terrariums" / "living_graph", io="headless"
        )
        root = engine.get_creature("root")
        largest = 0

        def alone_again() -> bool:
            nonlocal largest
            largest = max(largest, len(engine.list_creatures()))
            return largest == 3 and len(engine.list_creatures()) == 1

        await root.run("A care sheet for moss, checked.", timeout=30)
        await wait_until(alone_again)


async def test_another_machine_does_the_work_and_reports(tmp_path, monkeypatch):
    """root starts a creature on the worker, gets its answer and lets it go."""
    answers = [
        ("on Linux", _call("group_status")),
        (
            "w1",
            _call(
                "group_add_node",
                config_path="@kt-biome/creatures/general",
                name="tester",
                machine="w1",
                task="Run them.",
            ),
        ),
        ("Run them.", _call("group_send", to="root", message="One of two fails.")),
        ("One of two fails.", _call("group_remove_node", creature_id="tester")),
        "OK.",
    ]
    install_llm_seam(monkeypatch, lambda: _model(*answers, kind=_Member))
    node = make_node(tmp_path / "sessions")

    async def host_of(_token):
        return await node.open()

    door = Door(WebSocketTransport(), host_of)
    await door.open("127.0.0.1", 0)
    there, worker = Terrarium(), None
    turns = there.subscribe(EventFilter(kinds={EventKind.CREATURE_TURN}))
    try:
        await node.begin()
        worker = await join(door, "w1")
        NodeParts(there, worker)
        await wait_until(lambda: node.service.connected_nodes() == ("w1",))
        recipe = str(EXAMPLES / "terrariums" / "another_machine")
        await lifecycle.start_terrarium(
            node.service, config_path=recipe, pwd=str(tmp_path)
        )
        root = node.engine.get_creature("root")
        await root.run("Do the tests pass on Linux?", timeout=30)
        worked = await asyncio.wait_for(anext(turns), 30)
        assert worked.creature_id not in node.engine
        await wait_until(lambda: '"removed"' in read_by(root))
        assert "One of two fails." in read_by(root)
        assert not there.list_creatures()
    finally:
        if worker is not None:
            await worker.stop()
        await door.close()
        await node.stop()
        await there.shutdown()


async def test_work_that_is_handed_in_goes_out_after_the_yes(tmp_path, monkeypatch):
    """The work comes over the wire, a remark goes back on the channel, a yes ends it."""
    asked = _call("ask", title="Put it online?", then=["echo online > sent.txt"])
    answers = [
        ("over 100", "Changed."),
        ("Changed.", asked),
        ("Exactly 100", _say("again", "Start at 100.")),
        ("Start at 100.", "It starts at 100."),
        ("It starts at 100.", asked),
        ("without asking", _call("bash", command="echo online > sent.txt")),
        "OK.",
    ]
    install_llm_seam(monkeypatch, lambda: _model(*answers, kind=_Member))
    async with Terrarium() as engine:
        await engine.apply_recipe(
            EXAMPLES / "terrariums" / "hand_in", io="headless", pwd=str(tmp_path)
        )
        checker = engine.get_creature("checker")
        desk = checker.agent.output_router.widgets.questions
        await engine.get_creature("writer").run("Free shipping over 100.", timeout=30)

        await wait_until(lambda: len(desk.open()) == 1)
        [first] = desk.open()
        remarks = [{"place": "shipping.md:3", "text": "Exactly 100 is free too."}]
        desk.answer(UIReply(first.id, "submit", {"remarks": remarks}))
        await wait_until(
            lambda: [one.id for one in desk.open()] not in ([], [first.id])
        )
        assert not (tmp_path / "sent.txt").exists()

        [second] = desk.open()
        desk.answer(UIReply(second.id, "yes", {}))
        await wait_until((tmp_path / "sent.txt").exists)


async def test_the_conversational_creature_talks_until_its_input_ends(
    monkeypatch, capsys
):
    """Its own input and output: two spoken lines, two answers, and it stops."""
    monkeypatch.setattr(sys, "stdin", io.StringIO("hello\nand you?\n"))
    model = _model(("hello", "Hi!"), ("and you?", "Fine."))
    folder = EXAMPLES / "agent-apps" / "conversational"
    agent = await Agent.build(folder, llm=model)
    await agent.run_forever()
    said = capsys.readouterr().out
    assert said.index("Hi!") < said.index("Fine.")


PLAN = json.dumps(
    [
        {"id": "t1", "description": "Write the headline"},
        {"id": "t2", "description": "Look at it", "depends_on": ["t1"]},
    ]
)

# Script -> the answers of its models, and what it prints when they give them.
RUNS = {
    "batch_grading": (
        [("score.json", 'call:write {"path": "score.json", "content": "{}"}'), "Done."],
        "1/1 ok.",
    ),
    "custom_tools": (
        [("two ferns", 'call:reserve {"item": "fern", "quantity": 2}'), "Reserved."],
        "[tools used: ['reserve']]",
    ),
    "debate_arena": (["A point.\nSCORE: PROPOSER"], "Proposer: 4 rounds"),
    "ensemble_voting": (["Clouds."], "Best answer:\nClouds."),
    "pipeline_transforms": (
        [("Alice Chen", '[{"name": "Alice", "role": "CTO"}]'), "Decides."],
        "**Alice** — CTO\n  Decides.",
    ),
    "programmatic_chat": (["Plants in a jar."], "A: Plants in a jar."),
    "review_loop": (
        [
            ("good enough", '{"approved": false, "remarks": "Shorter."}'),
            ("good enough", '{"approved": true, "remarks": "Fine."}'),
            "A haiku.",
        ],
        "Approved after 2 round(s)!",
    ),
    "smart_router": ([("JSON Schema", '"code"'), "Fixed."], "Response:\nFixed."),
    "task_orchestrator": (
        [("JSON Schema", PLAN), "Fresh coffee."],
        "Completed 2 sub-tasks",
    ),
    "terrarium_flow": (["APPROVED A fern."], "reviewer: APPROVED A fern."),
    "terrarium_hotplug": (["OK"], "[split] result=split"),
    "terrarium_recipe": (
        [("off-by-one", _say("results", "Fixed.")), "Done."],
        "#results coder: Fixed.",
    ),
}


def _run(script: Path, answers, tmp_path, monkeypatch) -> None:
    """Run a copy of ``script`` as ``python script.py`` does, in an empty folder."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", [script.name])
    install_llm_seam(monkeypatch, lambda: _model(*answers))
    runpy.run_path(str(script), run_name="__main__")


@pytest.mark.parametrize(
    "name", sorted({path.stem for path in SCRIPTS} - {BOT, SERVICE})
)
def test_a_script_does_what_it_is_for(name, tmp_path, monkeypatch, capsys):
    copy = Path(shutil.copy(EXAMPLES / "code" / f"{name}.py", tmp_path))
    (tmp_path / "submissions" / "first").mkdir(parents=True)
    answers, printed = RUNS[name]
    _run(copy, answers, tmp_path, monkeypatch)
    assert printed in capsys.readouterr().out


def test_the_web_service_has_a_team_for_each_open_page(monkeypatch):
    """The page hears the member it wrote to and the one that reads after it."""
    install_llm_seam(
        monkeypatch, lambda: _model(("a fern", "Water it."), "Good for the fern.")
    )
    script = EXAMPLES / "code" / f"{SERVICE}.py"
    app = runpy.run_path(str(script), run_name=SERVICE)["app"]
    with TestClient(app) as client:
        assert "WebSocket" in client.get("/").text
        engine = app.state.engine
        for _ in range(2):
            with client.websocket_connect("/team") as page:
                page.send_text("I bought a fern.")
                said = []
                while sum(part["kind"] == "text" for part in said) < 2:
                    said.append(page.receive_json())
                assert [
                    (part["who"], part["text"])
                    for part in said
                    if part["kind"] == "text"
                ] == [("clerk", "Water it."), ("checker", "Good for the fern.")]
                page.close()
                deadline = time.monotonic() + 20
                while engine.list_creatures() and time.monotonic() < deadline:
                    time.sleep(0.02)
                assert engine.list_creatures() == []


def test_the_novel_terrarium_writes_its_book(tmp_path, monkeypatch, capsys):
    folder = tmp_path / "novel_terrarium"
    shutil.copytree(EXAMPLES / "terrariums" / "novel_terrarium", folder)
    answers = [
        ("lighthouse", _say("ideas", "A keeper without a sea")),
        ("without a sea", _say("outline", "Chapter 1 of 1")),
        ("Chapter 1 of 1", _say("draft", "novel.md is ready")),
        "Done.",
    ]
    _run(folder / "run.py", answers, tmp_path, monkeypatch)
    assert "#draft writer: novel.md is ready" in capsys.readouterr().out


@pytest.mark.parametrize(
    "script", [*SCRIPTS, *sorted((EXAMPLES / "plugins").glob("*.py"))], ids=_name
)
def test_the_imports_of_a_script_exist(script):
    """The parts of KT it names are there, also where it cannot run without a login."""
    for node in ast.walk(ast.parse(script.read_text("utf-8"))):
        if isinstance(node, ast.ImportFrom) and (node.module or "").startswith(
            "kohakuterrarium"
        ):
            module = importlib.import_module(node.module)
            for alias in node.names:
                assert hasattr(module, alias.name), f"{node.module}.{alias.name}"


async def test_the_budget_plugin_ends_a_turn_and_refuses_the_next(tmp_path):
    """Beside the prompt plugin, whose rules and time the model gets."""
    creature = tmp_path / "creature"
    shutil.copytree(EXAMPLES / "plugins", creature / "plugins")
    (creature / "RULES.md").write_text("- Answer in verse.", "utf-8")
    plugins = [
        *_printed_parts("plugins", EXAMPLES / "plugins" / "budget_enforcer.py"),
        *_printed_parts("plugins", EXAMPLES / "plugins" / "prompt_injector.py"),
    ]
    plugins[0]["options"]["max_tokens"] = 100
    config = {
        "name": "poet",
        "system_prompt": "x",
        "tools": [{"name": "glob", "type": "builtin"}],
        "plugins": plugins,
    }
    (creature / "config.yaml").write_text(yaml.safe_dump(config), "utf-8")
    used = {"prompt_tokens": 60, "completion_tokens": 0, "total_tokens": 60}
    model = _Model(
        [
            ScriptEntry("A verse.", usage=used),
            ScriptEntry('call:glob {"pattern": "*.md"}', usage=used),
            ScriptEntry("Never asked for."),
        ]
    )
    session = tmp_path / "poet.kohakutr"
    async with Terrarium() as engine:
        poet = await engine.add_creature(
            creature, llm=model, io="headless", pwd=creature, session=session
        )
        assert (await poet.run("Hi")).text == "A verse."
        request = model.call_log[0]
        assert "Always respond in formal English." in request[0]["content"]
        assert "Answer in verse." in request[0]["content"]
        assert "Current time" in request[-1]["content"]

        await poet.run("Which files are there?")
        assert model.call_count == 2
        refused = await poet.run("And now?", raise_on_error=False)
        assert not refused.ok and "token budget" in refused.error
        assert model.call_count == 2


def _printed_parts(kind: str, page: Path) -> list[dict]:
    """The entries under ``kind:`` in the config that ``page`` prints."""
    lines = page.read_text("utf-8").splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == f"{kind}:")
    block = itertools.takewhile(
        lambda line: not line.startswith(("```", '"""')), lines[start:]
    )
    return yaml.safe_load(textwrap.dedent("\n".join(block)))[kind]


@pytest.mark.parametrize(
    "plugin", sorted((EXAMPLES / "plugins").glob("*.py")), ids=lambda path: path.stem
)
def test_a_plugin_loads_with_the_config_it_prints(plugin, tmp_path):
    (tmp_path / "plugins").mkdir()
    shutil.copy(plugin, tmp_path / "plugins")
    printed = _printed_parts("plugins", plugin)
    manager = init_plugins(printed, ModuleLoader(tmp_path), strict=True)
    assert {entry["name"] for entry in printed} <= {
        entry["name"] for entry in manager.list_plugins()
    }


def test_the_json_tools_load_with_the_config_they_print(tmp_path):
    source = EXAMPLES / "plugins" / "json_tools"
    shutil.copytree(source, tmp_path / "json_tools")
    config = {
        "name": "json",
        "system_prompt": "x",
        "tools": _printed_parts("tools", source / "README.md"),
    }
    (tmp_path / "config.yaml").write_text(yaml.safe_dump(config), "utf-8")
    report = validate.creature(tmp_path, llm_binding=ScriptedLLM(["ok"]))
    assert {"json_read", "json_write"} <= set(report.tools)
