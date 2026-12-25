"""The first package of a developer, as the tutorial writes it, and what KT says when a
part of it is wrong."""

import asyncio
import importlib
import json
import re
import shlex
import shutil
import subprocess
import sys
import threading
from dataclasses import replace
from pathlib import Path

import pytest

from kohakuterrarium import Agent, Terrarium, errors, validate
from kohakuterrarium.builtins.module_words import ModuleWords
from kohakuterrarium.cli.extension.scaffold import scaffold_package
from kohakuterrarium.core.config.words import in_all_languages
from kohakuterrarium.core.turn import Activity
from kohakuterrarium.hosting import loop_ending
from kohakuterrarium.hosting.loop_watchdog import LoopWatchdog, WatchdogSettings
from kohakuterrarium.modules.output.base import BaseOutputModule
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.packages.install import install_package
from kohakuterrarium.packages.manifest import manifest_notes
from kohakuterrarium.studio.catalog.introspect import plugin_schema
from kohakuterrarium.terrarium import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.utils import loop_steps
from tests.helpers.terminal.kt_here import kt_here

DOCS = Path(__file__).resolve().parents[3] / "docs"
CLERK = "@shopkit/creatures/clerk"
TOOL = "shopkit/tools/reserve.py"
PLUGIN = "shopkit/plugins/order_limit.py"
CONFIG = "creatures/clerk/config.yaml"
MANIFEST = "kohaku.yaml"
RESULT = 'return ToolResult(output=f"Reserved {quantity} x {item}.")'

_FILE = re.compile(r"^`(shopkit/[^`]+)`[:：]\n\n```\w+\n(.*?)^```$", re.M | re.S)


def _write_tutorial(folder: Path, language: str = "en") -> Path:
    page = DOCS / language / "tutorials" / "first-package.md"
    for name, text in _FILE.findall(page.read_text("utf-8")):
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, "utf-8")
    return folder / "shopkit"


def _write_words(package: Path, language: str, words: dict | str) -> None:
    """The texts of the package for its modules in ``language``."""
    text = words if isinstance(words, str) else json.dumps(words, indent=2)
    (package / "module_words").mkdir(exist_ok=True)
    (package / "module_words" / f"{language}.json").write_text(text, "utf-8")


def _forget_its_code() -> None:
    """As in a new process: the next creature imports the files as they are now."""
    for name in [name for name in sys.modules if name.split(".")[0] == "shopkit"]:
        del sys.modules[name]


@pytest.fixture
def package(tmp_path, monkeypatch):
    """The package of the tutorial, linked; the working directory is beside it."""
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setattr(sys, "path", [str(tmp_path), *sys.path])
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    monkeypatch.chdir(tmp_path)
    _forget_its_code()
    root = _write_tutorial(tmp_path)
    install_package(str(root), editable=True)
    yield root
    _forget_its_code()


def _change(root: Path, name: str, old: str, new: str) -> None:
    text = (root / name).read_text("utf-8")
    assert old in text
    (root / name).write_text(text.replace(old, new, 1), "utf-8")
    _forget_its_code()


async def _reserve(
    *quantities: int, shelf: BaseOutputModule | None = None
) -> tuple[list[str], list[dict], list[str]]:
    """The results the model reads, the notes of the session and those of the config."""
    wanted = [{"item": "fern", "quantity": quantity} for quantity in quantities]
    calls = [ScriptEntry(calls=[("reserve", one)]) for one in wanted]
    model = ScriptedLLM([*calls, "Done."])
    notes = []

    async def listen(events):
        async for event in events:
            if isinstance(event, Activity) and event.kind == "file_note":
                notes.append(event.metadata["note"])

    async with Terrarium() as engine:
        clerk = await engine.add_creature(CLERK, llm=model, io="headless")
        if shelf is not None:
            clerk.agent.output_router.named_outputs["shelf"] = shelf
            clerk.agent.output_router.add_secondary(shelf)
        async with clerk.attach() as events:
            listener = asyncio.create_task(listen(events))
            await clerk.run("Three ferns, please.", timeout=30)
            await asyncio.sleep(0)
        listener.cancel()
        read = [m["content"] for m in model.last_messages if m["role"] == "tool"]
        return read, notes, list(clerk.agent.config_notes)


@pytest.mark.parametrize("language", ["en", "zh-TW", "zh-CN"])
async def test_the_tutorial_works_as_it_is_written(package, language):
    """Its tool, plugin, setting and creature; a change counts without an install, also
    from the folder that holds one of the same name."""
    shutil.rmtree(package)
    _write_tutorial(package.parent, language)
    assert manifest_notes(package) == []
    report = validate.creature(CLERK, llm_binding=ScriptedLLM(["ok"]))
    assert "reserve" in report.tools and not report.warnings
    assert "order_limit" in report.plugins and "sandbox" not in report.plugins

    results, notes, _ = await _reserve(3, 2)
    assert "At most 2" in results[0] and "Reserved 2 x fern." in results[1]
    assert notes == []

    _change(package, CONFIG, "most: 2", "most: 4")
    _change(package, TOOL, "Reserved {quantity}", "Put aside {quantity}")
    results, _, _ = await _reserve(3)
    assert "Put aside 3 x fern." in results[0]


@pytest.mark.parametrize("language", ["en", "zh-TW", "zh-CN"])
def test_the_command_writes_the_files_of_the_tutorial(tmp_path, language):
    page = (DOCS / language / "tutorials" / "first-package.md").read_text("utf-8")
    written = scaffold_package("shopkit", tmp_path, ui=False)
    assert {
        path.relative_to(tmp_path).as_posix(): path.read_text("utf-8")
        for path in written
    } == dict(_FILE.findall(page))


def test_a_new_package_works_at_once(package, monkeypatch, capsys):
    """Under any name: what the command says next installs it, and its own test passes."""
    kt = kt_here(monkeypatch, capsys)
    said = kt("extension", "new", "json")
    install, run = [line.split(maxsplit=1)[1] for line in said.splitlines()[-2:]]
    kt("validate", "json")
    kt(*shlex.split(install))
    creature = shlex.split(run)[1]
    assert "order_limit" in kt("info", creature)
    assert validate.creature(creature, llm_binding=ScriptedLLM(["ok"])).tools

    tests = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "json"]
    done = subprocess.run(tests, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stdout + done.stderr


# What is wrong -> file, the right text, the wrong one, and what the error has to name.
UNUSABLE = {
    "tool name": (CONFIG, "name: reserve", "name: reserv", ["'reserve'"]),
    "plugin name": (CONFIG, "name: order_limit", "name: order_limt", ["'order_limit'"]),
    "no type": (
        CONFIG,
        "name: reserve\n    type: package",
        "name: reserve",
        ["`type: package`", "'shopkit'"],
    ),
    "type": (CONFIG, "type: package", "type: pakage", ["builtin, package, custom"]),
    "setting": (CONFIG, "most: 2", "most: two", ["'most'", "integer"]),
    "class": (MANIFEST, "class: ReserveTool", "class: Reservtool", ["'ReserveTool'"]),
    "no class": (MANIFEST, "    class: ReserveTool\n", "", ["'shopkit'", "`class`"]),
    "module": (
        MANIFEST,
        "module: shopkit.tools.reserve",
        "module: shopkit.tool.reserve",
        ["'shopkit.tool'"],
    ),
    "module as a file": (
        MANIFEST,
        "module: shopkit.tools.reserve",
        "module: ./shopkit/tools/reserve.py",
        ["shopkit.tools.reserve"],
    ),
    "library": (
        TOOL,
        "from kohakuterrarium",
        "import no_such_library\nfrom kohakuterrarium",
        ["'no_such_library'", "`python_dependencies`"],
    ),
    "function without @tool": (
        TOOL,
        "class ReserveTool",
        "def reserve(): ...\n\n\nReserveTool = reserve\n\n\nclass Other",
        ["`ReserveTool`", "@kohakuterrarium.tool", "reserve.py"],
    ),
    "neither class nor object": (
        MANIFEST,
        "class: ReserveTool",
        "class: STOCK",
        ["`STOCK`", "BaseTool", "reserve.py"],
    ),
    "no tool_name": (TOOL, '    tool_name = "reserve"\n', "", ["`tool_name`"]),
    "no _execute": (TOOL, "def _execute", "def run_it", ["`_execute`"]),
    "no BaseTool": (TOOL, "(BaseTool)", "", ["BaseTool"]),
}


def _use_function(package: Path) -> None:
    """``reserve`` as the function that the tutorial shows for a tool without settings."""
    page = (DOCS / "en" / "tutorials" / "first-package.md").read_text("utf-8")
    [code] = re.findall(r"```python\n(import kohaku.*?@kt\.tool\n.*?)```", page, re.S)
    (package / TOOL).write_text(code, "utf-8")
    _change(package, MANIFEST, "class: ReserveTool", "class: reserve")


async def test_a_function_and_ready_objects_are_parts_too(package):
    """A tool made of a function; a plugin and a sub-agent that a module has ready. Two
    creatures do not share such an object."""
    _use_function(package)
    _change(
        package,
        PLUGIN,
        "class OrderLimit(BasePlugin):",
        "from kohakuterrarium.modules.subagent.config import SubAgentConfig\n\n"
        "HELPER = SubAgentConfig(name='helper', description='Counts pots.')\n\n\n"
        "class OrderLimit(BasePlugin):",
    )
    text = (package / PLUGIN).read_text("utf-8")
    (package / PLUGIN).write_text(text + "\n\nLIMIT = OrderLimit(most=1)\n", "utf-8")
    _change(package, MANIFEST, "class: OrderLimit", "class: LIMIT")
    _change(
        package,
        MANIFEST,
        "skills:",
        "subagents:\n  - {name: helper, module: shopkit.plugins.order_limit}\n\nskills:",
    )
    _change(package, CONFIG, "    options:\n      most: 2\n", "")
    _change(
        package,
        CONFIG,
        "skills:",
        "subagents:\n  - {name: helper, type: package}\n\nskills:",
    )

    results, _, told = await _reserve(2, 1)
    assert "At most 1" in results[0] and "Reserved 1 x fern." in results[1]
    assert told == []

    one, other = [
        await Agent.build(CLERK, llm=ScriptedLLM(["ok"]), io="headless")
        for _ in range(2)
    ]
    assert one.subagent_manager.get_config("helper").description == "Counts pots."
    one.plugins.get_plugin("order_limit").set_options({"most": 5})
    assert other.plugins.get_plugin("order_limit").options["most"] == 1


async def test_its_words_and_settings_are_shown(package):
    """What the package says in another language, in the modules of a creature, in the
    terminal and in Studio: of its parts, and of the settings of its plugin."""
    for part in ("class: ReserveTool", "class: OrderLimit"):
        said = "description_i18n: {ja: 'KOTOBA'}"
        _change(package, MANIFEST, part, f"{part}\n    {said}")
    limit = "settings.moduleInfo.plugin.order_limit"
    _write_words(package, "ja", {f"{limit}.most.label": "SUU", limit: "not this one"})
    _write_words(package, "de", {"settings.moduleField.most.doc": "WIE VIELE"})
    _write_words(package, "ko", "{ this is no JSON")
    async with Terrarium() as engine:
        clerk = await engine.add_creature(CLERK, llm=ScriptedLLM(["ok"]), io="headless")
        service = LocalTerrariumService(engine)
        rows = await service.list_modules(clerk.creature_id)
        opened = await service.get_module_options(
            clerk.creature_id, "plugin", "order_limit"
        )
    shown = {one["name"]: one for one in rows}
    for name in ("reserve", "order_limit"):
        assert ModuleWords(shown[name], "ja").about == "KOTOBA"
        assert ModuleWords(shown[name], "de").about == shown[name]["description"]
    declared = plugin_schema("order_limit", "shopkit.plugins.order_limit")
    for schema in (
        shown["order_limit"]["schema"],
        opened["schema"],
        declared["schema"],
    ):
        spec = schema["most"]
        for language, label, doc in (
            ("ja", "SUU", spec["doc"]),
            ("de", None, "WIE VIELE"),
            ("ko", None, spec["doc"]),
        ):
            words = ModuleWords(shown["order_limit"], language)
            assert words.option("most", "label", spec) == label
            assert words.option("most", "doc", spec) == doc
    assert declared["schema"]["most"]["type"] == "int"
    assert plugin_schema("order_limit", "another.module") is None


# What is wrong in a package -> file, the right text, the wrong one, and what the line
# that `kt validate` names has in it.
FAULTS = {
    "class": (
        MANIFEST,
        "class: ReserveTool",
        "class: Reservetool",
        "class: Reservetool",
    ),
    "no file": (
        MANIFEST,
        "path: skills/plant-care",
        "path: skills/lost",
        "skills/lost",
    ),
    "folder": (
        MANIFEST,
        "  - name: clerk\n",
        "  - name: clerk\n  - name: nobody\n",
        "nobody",
    ),
    "library": (
        MANIFEST,
        "version:",
        "python_dependencies: [httpx >> 3]\nversion:",
        "httpx >> 3",
    ),
    "code": (
        PLUGIN,
        "    async def pre",
        "    x = undefined\n\n    async def pre",
        "x = undefined",
    ),
    "input": (CONFIG, "tools:", "input: {type: discrod}\n\ntools:", "discrod"),
    "tool": (CONFIG, "tools:\n", "tools:\n  - raed\n", "- raed"),
    "skill": (CONFIG, "  - plant-care", "  - plant-cre", "plant-cre"),
}


def _named_lines(said: str, root: Path) -> list[str]:
    """The line of the package that each fault of ``kt validate`` points at."""
    found = []
    for line in said.splitlines():
        if place := re.match(r"(.+?\.\w+):(\d+): (?!note:)", line):
            lines = (root.parent / place[1]).read_text("utf-8").splitlines()
            found.append(lines[int(place[2]) - 1])
    return found


def test_the_check_names_words_that_fit_nothing(package, monkeypatch, capsys):
    """They are notes: the package works without them."""
    limit = "settings.moduleInfo.plugin.order_limit"
    wrong = {
        f"{limit}.mots.label": "x",
        "settings.moduleInfo.tool.resreve": "x",
        "settings.moduleValue.never": "x",
        f"{limit}.most.placeholder": 5,
    }
    right = {f"{limit}.most.doc": "x", "settings.moduleInfo.tool.reserve": "x"}
    _write_words(package, "de", {**right, **wrong})
    _write_words(package, "zh", {})
    _write_words(package, "ja", '{\n  "a": 1,,\n}')
    said = kt_here(monkeypatch, capsys)("validate", "shopkit")
    notes = [line for line in said.splitlines() if "module_words" in line]
    for key in wrong:
        assert sum(f"`{key}`" in line for line in notes) == 1, key
    assert f"did you mean `{limit}.most.label`" in said
    assert any("zh.json:1:" in line for line in notes)
    assert any("ja.json:2:" in line for line in notes)
    assert len(notes) == len(wrong) + 2


def test_the_check_names_every_fault_with_its_line(package, monkeypatch, capsys):
    """Before an install, without a model, for a CI: also a package that is mended."""
    kt = kt_here(monkeypatch, capsys)
    kt("uninstall", "shopkit")
    assert package.is_dir()
    _change(
        package,
        CONFIG,
        "name: clerk",
        '# base_config: "@kt-other/creatures/x"\nname: clerk',
    )
    said = kt("validate", "shopkit")
    assert _named_lines(said, package) == [] and "kt-other" not in said

    for name, right, wrong, _ in FAULTS.values():
        _change(package, name, right, wrong)
    lines = _named_lines(kt("validate", "shopkit", ends=1), package)
    for wrong, (_, _, _, part) in FAULTS.items():
        assert any(part in line for line in lines), (wrong, lines)
    assert len(lines) == len(FAULTS)
    with pytest.raises(errors.PackageError, match="Reservetool"):
        validate.package(package)
    assert "Reservetool" in kt("doctor", "shopkit", ends=1)
    assert "shopkit" not in kt("list")

    for name, right, wrong, _ in reversed(FAULTS.values()):
        _change(package, name, wrong, right)
    monkeypatch.chdir(package)
    assert _named_lines(kt("validate"), package) == []


def test_a_tool_that_is_gone_is_told_to_who_lists_it(package, tmp_path):
    """Not to who inherits it from the package of somebody else."""
    _change(package, CONFIG, "\ntools:\n", "\ntools:\n  - show_card\n")
    heir = tmp_path / "heir"
    heir.mkdir()
    own = f"name: heir\nbase_config: '{CLERK}'\n"

    def warnings(creature: str | Path) -> str:
        model = ScriptedLLM(["ok"])
        return " ".join(validate.creature(creature, llm_binding=model).warnings)

    (heir / "config.yaml").write_text(own, "utf-8")
    assert "show_card" in warnings(CLERK)
    assert "show_card" not in warnings(heir)
    (heir / "config.yaml").write_text(own + "tools: [show_card]\n", "utf-8")
    assert "show_card" in warnings(heir)


@pytest.mark.parametrize("wrong", UNUSABLE)
async def test_a_part_that_cannot_be_used_says_what_to_do(package, wrong):
    name, right, written, named = UNUSABLE[wrong]
    _change(package, name, right, written)
    with pytest.raises(errors.ConfigError) as caught:
        await Agent.build(CLERK, llm=ScriptedLLM(["ok"]), io="headless")
    for part in named:
        assert part in str(caught.value)


async def test_parts_for_an_older_kt_are_left_out_by_name(package):
    """A tool, a plugin and a trigger that import what this KT has elsewhere or no more:
    the creature starts and works without them, also when it is built strictly."""
    moved = "kohakuterrarium.builtins.tools.search_memory"
    gone = "kohakuterrarium.modules.subagent.interactive"
    _change(
        package,
        TOOL,
        "from kohakuterrarium",
        f"from {moved} import SearchMemoryTool\nfrom kohakuterrarium",
    )
    _change(
        package,
        PLUGIN,
        "from kohakuterrarium",
        "from kohakuterrarium.utils.async_utils import to_thread\nfrom kohakuterrarium",
    )
    (package / "shopkit/watch.py").write_text(f"import {gone}\n", "utf-8")
    _change(
        package,
        CONFIG,
        "tools:\n",
        "triggers:\n  - {name: watch, type: package, module: shopkit.watch, class: Watch}"
        "\n\ntools:\n  - glob\n",
    )

    agent = await Agent.build(CLERK, llm=ScriptedLLM(["Hello."]), io="headless")
    await agent.start()
    try:
        assert (await agent.run("Hello?")).text == "Hello."
    finally:
        await agent.stop()
    assert "glob" in agent.registry.list_tools()
    assert "reserve" not in agent.registry.list_tools()
    assert agent.plugins.get_plugin("order_limit") is None

    told = {
        part: [note for note in agent.config_notes if part in note]
        for part in (moved, "kohakuterrarium.utils.async_utils.to_thread", gone)
    }
    for part, notes in told.items():
        assert notes, (part, agent.config_notes)
        for note in notes:
            assert "python_dependencies" not in note
            german = in_all_languages(note)["de"]
            assert part in german and "Failed" not in german
    assert "kohakuterrarium.builtins.tools.search_history" in told[moved][0]

    with pytest.raises(errors.PackageError, match=re.escape(moved)):
        validate.package(package)


# What the tool does instead of returning a ToolResult -> what the model reads of it.
RESULTS = {
    "text": ('return "Reserved."', "Reserved."),
    "dict": ("return {'left': 6}", "{'left': 6}"),
    "number as output": ("return ToolResult(output=6)", "6"),
    "nothing": ("pass", "ReserveTool._execute returned nothing"),
    "no await": ("return ToolResult(output=asyncio.sleep(0))", "`await`"),
}


@pytest.mark.parametrize("returned", RESULTS)
@pytest.mark.parametrize("function", ["async def _execute", "def _execute"])
async def test_what_a_tool_returns_reaches_the_model(package, returned, function):
    code, read = RESULTS[returned]
    _change(package, TOOL, "async def _execute", function)
    _change(package, TOOL, RESULT, code)
    _change(package, TOOL, "from kohaku", "import asyncio\nfrom kohaku")
    results, _, _ = await _reserve(1)
    assert read in results[0]


# What the hook does wrong -> what the note says of it.
HOOKS = {
    "raises": ("raise ValueError('no stock list')", "no stock list"),
    "returns a text": ("return 'fine'", "str"),
}


@pytest.mark.parametrize("wrong", HOOKS)
async def test_a_failing_hook_is_told_once_and_the_call_goes_on(package, wrong):
    code, said = HOOKS[wrong]
    _change(
        package,
        PLUGIN,
        '        if kwargs.get("tool_name") != "reserve":',
        f'        if kwargs.get("tool_name") == "reserve":\n            {code}\n'
        '        if kwargs.get("tool_name") != "reserve":',
    )
    results, notes, _ = await _reserve(1, 1)
    assert [("Reserved 1" in result) for result in results] == [True, True]
    [note] = notes
    assert (note["kind"], note["plugin"]) == ("plugin_failed", "order_limit")
    assert note["hook"] == "pre_tool_execute" and said in note["error"]


async def test_a_plugin_that_never_works_is_named_before_the_first_turn(package):
    """A hook with a slip in its name, one that fails at the start, and a base class
    whose ``__init__`` was not called."""
    _change(package, PLUGIN, "        super().__init__()\n", "")
    _change(
        package,
        PLUGIN,
        "    async def pre_tool_execute",
        "    async def on_load(self, context):\n"
        "        raise RuntimeError('no database')\n\n"
        "    async def pre_tool_exec",
    )
    results, notes, told = await _reserve(3)
    assert "Reserved 3 x fern." in results[0] and notes == []
    slip, start = told
    assert "`pre_tool_exec`" in slip and "'pre_tool_execute'" in slip
    assert "on_load" in start and "no database" in start


# What holds up everybody -> file, the right text, the wrong one, what the first result
# says, and the part and hook that the user is told of.
HOLDING = {
    "a tool that never awaits": (
        TOOL,
        RESULT,
        "while quantity > 1: pass\n        " + RESULT,
        "reserve.py:25. ",
        ("reserve", None),
    ),
    "a tool that waits in one call": (
        TOOL,
        RESULT,
        "time.sleep(1.5 if quantity > 1 else 0)\n        " + RESULT,
        "reserve.py:25. ",
        ("reserve", None),
    ),
    "a hook that sleeps": (
        PLUGIN,
        '        if kwargs.get("tool_name")',
        '        time.sleep(0.2)\n        if kwargs.get("tool_name")',
        "Reserved 2 x fern.",
        ("order_limit", "pre_tool_execute"),
    ),
}


@pytest.mark.parametrize("fault", HOLDING)
async def test_code_that_holds_up_everybody_is_ended_and_named(
    package, monkeypatch, fault
):
    """The creature goes on with its next call, and the user hears whose code it was."""
    file, right, wrong, said, (part, hook) = HOLDING[fault]
    _change(package, file, "from kohaku", "import time\n\nfrom kohaku")
    _change(package, file, right, wrong)
    monkeypatch.setattr(loop_steps, "HELD_SECONDS", 0.1)
    monkeypatch.setattr(loop_ending, "_STILL_SECONDS", 0.05)
    settings = WatchdogSettings(threshold=0.05, log_every=0, end_after=0.5)
    if "one call" in fault:
        settings = replace(settings, end_after=0.1)
        monkeypatch.setattr(loop_ending, "WAITING_TIMES", 2)
    watchdog = LoopWatchdog(settings)
    watchdog.start()
    try:
        results, notes, _ = await _reserve(2, 1)
    finally:
        watchdog.stop()
    assert said in results[0] and "Reserved 1 x fern." in results[1]
    [note] = notes
    assert note["kind"] == "held_up" and note["package"] == "shopkit 0.1.0"
    assert (note["part"], note.get("hook")) == (part, hook)


# How a plugin gives the model one text over and over.
REPEATING = {
    "in the messages": (
        "async def pre_llm_call(self, messages, **kwargs):\n"
        "        self.kept = [*getattr(self, 'kept', []), SAID]\n"
        "        return [*messages, *self.kept]"
    ),
    "beside the newest message": (
        "async def on_load(self, context):\n"
        "        self.context = context\n\n"
        "    async def pre_llm_call(self, messages, **kwargs):\n"
        "        self.context.add_slip(SAID['content'], key='water')"
    ),
}


@pytest.mark.parametrize("way", REPEATING)
async def test_a_text_that_the_model_gets_again_and_again_is_told_once(package, way):
    said = 'SAID = {"role": "user", "content": "Water the ferns."}'
    _change(package, PLUGIN, "\n\nclass Order", f"\n\n{said}\n\n\nclass Order")
    hook = f"    {REPEATING[way]}\n\n    async def pre_tool_execute"
    _change(package, PLUGIN, "    async def pre_tool_execute", hook)
    results, notes, _ = await _reserve(*[1] * 7)
    assert len(results) == 7
    [note] = notes
    assert (note["kind"], note["part"]) == ("text_repeated", "order_limit")
    assert note["package"] == "shopkit 0.1.0"


async def test_an_output_that_always_fails_is_told_once_and_keeps_nobody_waiting(
    package, monkeypatch
):
    monkeypatch.syspath_prepend(package)
    (package / "shopkit/shelf.py").write_text(
        "from kohakuterrarium.modules.output.base import BaseOutputModule\n\n\n"
        "class Shelf(BaseOutputModule):\n"
        "    async def write(self, content):\n"
        "        raise OSError('the printer is off')\n\n"
        "    write_stream = write\n"
        "    on_processing_start = on_processing_end = flush = lambda self: self.write('')\n\n"
        "    def on_activity(self, activity_type, detail):\n"
        "        raise OSError('the printer is off')\n",
        "utf-8",
    )
    shelf = importlib.import_module("shopkit.shelf").Shelf()
    results, [note], _ = await _reserve(1, 1, shelf=shelf)
    assert [("Reserved 1" in result) for result in results] == [True, True]
    assert (note["kind"], note["part"]) == ("output_failed", "shelf")
    assert note["package"] == "shopkit 0.1.0" and "printer" in note["error"]


def test_a_manifest_that_says_nothing_is_noted(tmp_path):
    (tmp_path / MANIFEST).write_text("name: x\ntool: [{name: a}]\n", "utf-8")
    slip, empty = manifest_notes(tmp_path)
    assert "`tool`" in slip and "`tools`" in slip
    assert str(tmp_path) in empty


class _Plugin(BasePlugin):
    name = "given"


def _look(item: str) -> str:
    """Look an item up."""
    return item


@pytest.mark.parametrize(
    "parts, named",
    [
        ({"tools": [_look]}, "@kohakuterrarium.tool"),
        ({"plugins": [_Plugin]}, "_Plugin()"),
    ],
    ids=["function", "class"],
)
async def test_a_program_that_gives_the_wrong_thing_hears_what_to_give(
    package, parts, named
):
    with pytest.raises(errors.ConfigError, match=re.escape(named)):
        await Agent.build(CLERK, llm=ScriptedLLM(["ok"]), io="headless", **parts)


async def test_a_turn_from_another_event_loop_is_refused(package):
    """``asyncio.run`` in a thread of a web framework, which would wait for ever."""
    async with Terrarium() as engine:
        clerk = await engine.add_creature(
            CLERK, llm=ScriptedLLM(["Hello.", "Hello."]), io="headless"
        )
        raised = []

        def handler():
            try:
                asyncio.run(asyncio.wait_for(clerk.run("Hi"), 20))
            except Exception as exc:
                raised.append(exc)

        thread = threading.Thread(target=handler)
        thread.start()
        await asyncio.to_thread(thread.join)
        assert isinstance(raised[0], errors.WrongLoopError)

        loop = asyncio.get_running_loop()
        turn = asyncio.run_coroutine_threadsafe(clerk.run("Hi"), loop)
        assert (await asyncio.wrap_future(turn)).text == "Hello."
