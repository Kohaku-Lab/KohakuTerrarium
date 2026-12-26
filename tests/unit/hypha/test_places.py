"""Where a creature works: what a text names, and what each tool says of itself."""

import importlib
import re
from pathlib import Path

import pytest

import kohakuterrarium
from kohakuterrarium.hypha.errors import PlaceTextError
from kohakuterrarium.hypha.place import parse_place
from kohakuterrarium.hypha.works import WORDS, runs
from kohakuterrarium.modules.tool.base import BaseTool
from kohakuterrarium.modules.tool.function import FunctionTool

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
