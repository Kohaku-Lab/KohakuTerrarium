"""Where a creature works: what a text names, and what each tool says of itself."""

import base64
import importlib
import re
from pathlib import Path

import pytest

import kohakuterrarium
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig, ToolConfigItem
from kohakuterrarium.hypha.errors import PlaceTextError
from kohakuterrarium.hypha.place import parse_place
from kohakuterrarium.hypha.project import BROUGHT, ProjectCopy
from kohakuterrarium.hypha.saved import SavedPlaces
from kohakuterrarium.hypha.works import WORDS, runs
from kohakuterrarium.modules.tool.base import BaseTool
from kohakuterrarium.modules.tool.function import FunctionTool
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.utils.file.scope import FolderScope
from kohakuterrarium.utils.limits import Limits, under

ROOT = Path(kohakuterrarium.__file__).parent
TOOL_CLASS = re.compile(r"^class \w+\([^)]*Tool\b[^)]*\):", re.M)


@pytest.mark.parametrize(
    ("text", "kind", "target", "folder"),
    [
        ("dev@vps.example", "ssh", "dev@vps.example", ""),
        ("dev@vps.example:/srv/bot/", "ssh", "dev@vps.example", "/srv/bot"),
        ("station:app", "ssh", "station", "~/app"),
        ("dev@vps.example:2222:/srv", "ssh", "dev@vps.example:2222", "/srv"),
        ("ssh://dev@vps.example:2222/srv", "ssh", "dev@vps.example:2222", "/srv"),
        ("ssh://station/~/app", "ssh", "station", "~/app"),
        ("container:box:/work", "container", "box", "/work"),
        ("called:shed", "called", "shed", ""),
        ("Garden:/etc", "ssh", "dev@garden", "/etc"),
        ("Garden", "ssh", "dev@garden", "/srv"),
    ],
)
def test_a_text_names_one_place_and_its_written_form_the_same(
    text, kind, target, folder
):
    saved = {"Garden": parse_place("dev@garden:/srv")}
    place = parse_place(text, saved)
    assert (place.kind, place.target, place.folder) == (kind, target, folder)
    assert parse_place(place.written) == place


@pytest.mark.parametrize(
    "text",
    [
        "",
        "-oProxyCommand=calc",
        "ssh://-oProxyCommand=calc/x",
        "dev@host name",
        "dev@host\n-F/tmp/x",
        "container:--privileged",
        "container:a b",
        "C:\\work",
    ],
)
def test_a_text_never_becomes_an_option_of_ssh_or_docker(text):
    with pytest.raises(PlaceTextError):
        parse_place(text)


def _all(cls):
    for one in cls.__subclasses__():
        yield one
        yield from _all(one)


def test_every_tool_of_kt_says_where_it_works():
    # A tool that says nothing would be off at a server for no reason, or, taken for
    # one that needs no computer, act on this one.
    for file in ROOT.rglob("*.py"):
        if TOOL_CLASS.search(file.read_text(encoding="utf-8")):
            parts = file.relative_to(ROOT).with_suffix("").parts
            name = ".".join((ROOT.name, *parts)).removesuffix(".__init__")
            importlib.import_module(name)
    ours = {c for c in _all(BaseTool) if c.__module__.startswith("kohakuterrarium.")}
    assert len(ours) > 50
    silent = [
        c.__name__ for c in ours if c.works not in WORDS and c is not FunctionTool
    ]
    assert silent == []


def test_a_tool_from_outside_is_off_until_it_or_the_user_says_otherwise():
    read = importlib.import_module("kohakuterrarium.builtins.tools.files.read")

    class Theirs(read.ReadTool):
        """Built on a tool of KT, and may need the computer KT runs on."""

    class Says(read.ReadTool):
        """The same, and the author has thought of it."""

        works = "there"

    assert runs(read.ReadTool(), packages_too=False) == "there"
    assert runs(Theirs(), packages_too=False) == ""
    assert runs(Theirs(), packages_too=True) == "here"
    assert runs(Says(), packages_too=False) == "there"


async def test_an_account_without_commands_has_bash_at_an_opened_server_and_never_here(
    tmp_path,
):
    SavedPlaces().save("container:shed", "shed", for_accounts=True)
    config = AgentConfig(name="g", tools=[ToolConfigItem(name="bash")], works_at="shed")
    with under(Limits(FolderScope)):
        agent = Agent(config, llm=ScriptedLLM([]))
    assert "bash" in agent.executor.list_tools()
    await agent.work_at("", folder=str(tmp_path))
    assert "bash" not in agent.executor.list_tools()
    assert "bash" not in agent.registry.list_tools()


async def test_a_second_creature_at_a_place_leaves_the_files_of_the_first(tmp_path):
    folder, there = tmp_path / "shed", {"AGENTS.md": "be kind", "old.md": "gone soon"}

    class Hands:
        """The other computer, whose project has the files of ``there``."""

        place = parse_place("container:shed")

        async def ask(self, do, *, folder, known):
            texts = {n: base64.b64encode(t.encode()).decode() for n, t in there.items()}
            changed = {n: t for n, t in texts.items() if known.get(n) != t}
            return {"marks": texts, "changed": changed}

    first, second = ProjectCopy(folder), ProjectCopy(folder)
    first.begin()
    await first.follow(Hands())
    copy = folder / BROUGHT / "a1" / "picture.png"
    copy.parent.mkdir()
    copy.write_bytes(b"in use")
    second.begin()
    assert (folder / "AGENTS.md").read_text() == "be kind" and copy.exists()
    del there["old.md"]
    await second.follow(Hands())
    assert not (folder / "old.md").exists() and copy.exists()
