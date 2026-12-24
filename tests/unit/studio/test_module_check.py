"""Checking a module loads it as a creature would and reports why it cannot."""

import pytest

from kohakuterrarium.studio.editors.module_check import check_module
from kohakuterrarium.studio.editors.starters import list_starters
from kohakuterrarium.studio.editors.workspace.fs import LocalWorkspace


@pytest.fixture
def ws(tmp_path):
    return LocalWorkspace.open(tmp_path)


def _write(ws, kind, name, source):
    path = ws.module_kind_dir(kind) / f"{name}.py"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8")


def test_every_starter_checks_clean(ws):
    for starter in list_starters():
        if starter.kind == "creatures":
            continue
        name = f"{starter.kind}_{starter.id}"
        ws.scaffold_module(starter.kind, name, starter.id)
        result = check_module(ws, starter.kind, name)
        assert result["ok"], (name, result)
        assert result["loaded"]


def test_reports_a_syntax_error_with_its_line(ws):
    _write(ws, "tools", "bad", "x = 1\ndef (:\n")
    result = check_module(ws, "tools", "bad")
    assert result["ok"] is False
    assert result["errors"][0]["code"] == "syntax_error"
    assert result["errors"][0]["line"] == 2


def test_reports_a_failing_import_or_constructor(ws):
    _write(ws, "tools", "imp", "import not_a_real_module_xyz\nclass T:\n    pass\n")
    result = check_module(ws, "tools", "imp")
    assert result["errors"][0]["code"] == "load_failed"
    assert "not_a_real_module_xyz" in result["errors"][0]["message"]
    _write(
        ws,
        "plugins",
        "boom",
        "class P:\n    def __init__(self):\n        raise RuntimeError('nope')\n",
    )
    result = check_module(ws, "plugins", "boom")
    assert result["errors"][0]["message"] == "RuntimeError: nope"


def test_reports_the_wrong_base_type_and_nothing_to_load(ws):
    _write(ws, "tools", "plain", "class NotATool:\n    pass\n")
    result = check_module(ws, "tools", "plain")
    assert result["errors"][0] == {
        "code": "wrong_type",
        "message": "NotATool is not a BaseTool",
    }
    _write(ws, "subagents", "empty", "X = 1\n")
    assert (
        check_module(ws, "subagents", "empty")["errors"][0]["code"] == "nothing_to_load"
    )


def test_a_missing_module_is_not_found(ws):
    with pytest.raises(FileNotFoundError):
        check_module(ws, "tools", "ghost")


BELL = """\
from kohakuterrarium.modules.output.base import BaseOutputModule
class BellOutput(BaseOutputModule):
    async def write(self, content): ...
    async def write_stream(self, chunk): ...
    async def flush(self): ...
"""


@pytest.mark.parametrize(
    ("source", "works"),
    [
        (BELL, True),
        ("from crew.parts import BellOutput\n", False),
        ("from .parts import SOUND\n" + BELL, False),
        ("class Rope:\n    pass\n" + BELL, True),
    ],
    ids=["alone", "elsewhere", "neighbour", "named by the manifest"],
)
def test_it_is_known_before_whether_a_copy_loads(tmp_path, monkeypatch, source, works):
    root, mine = tmp_path / "theirs", tmp_path / "mine"
    (root / "crew").mkdir(parents=True)
    mine.mkdir()
    (root / "crew" / "__init__.py").touch()
    (root / "crew" / "parts.py").write_text("SOUND = 1\n" + BELL, "utf-8")
    (root / "crew" / "bell.py").write_text(source, "utf-8")
    (root / "kohaku.yaml").write_text(
        "name: crew\nio:\n- {name: bell, module: crew.bell, class: BellOutput}\n",
        "utf-8",
    )
    monkeypatch.syspath_prepend(root)
    theirs, mine = LocalWorkspace.open(root), LocalWorkspace.open(mine)

    mine.take_module_copy(theirs, "outputs", "bell")

    assert theirs.loads_as_copy("outputs", "bell") is works
    assert check_module(mine, "outputs", "bell")["ok"] is works
    told = {(part["name"], part["copy_loads"]) for part in theirs.parts()}
    assert ("bell", works) in told


DOORS = """\
from kohakuterrarium.modules.input.base import BaseInputModule
from kohakuterrarium.modules.output.base import BaseOutputModule
class DoorInput(BaseInputModule):
    async def get_input(self):
        return None
class Ring(BaseOutputModule):
    async def write(self, content): ...
    async def write_stream(self, chunk): ...
    async def flush(self): ...
class DoorOutput(Ring):
    async def write(self, content):
        print("door", content)
"""
BOTH = {"inputs": ("door_input", "DoorInput"), "outputs": ("door_output", "DoorOutput")}


def test_a_file_with_two_modules_is_read_saved_and_copied_by_the_named_class(tmp_path):
    """The form, a save, a renamed class, a copy and its check all mean one class."""
    theirs, mine = tmp_path / "theirs", tmp_path / "mine"
    (theirs / "crew").mkdir(parents=True)
    mine.mkdir()
    doors = theirs / "crew" / "doors.py"
    doors.write_text(DOORS, "utf-8")
    (theirs / "kohaku.yaml").write_text(
        "name: crew\nio:  # both ways\n"
        "- {name: door_input, module: crew.doors, class: DoorInput}\n"
        "- {name: door_output, module: crew.doors, class: DoorOutput}\n",
        "utf-8",
    )
    theirs, mine = LocalWorkspace.open(theirs), LocalWorkspace.open(mine)

    def shown(ws, kind, name):
        return ws.load_module(kind, name)["form"]["class_name"]

    for kind, (name, cls) in BOTH.items():
        assert shown(theirs, kind, name) == cls
        assert theirs.loads_as_copy(kind, name)
        mine.take_module_copy(theirs, kind, name)
        assert shown(mine, kind, name) == cls
        assert check_module(mine, kind, name)["ok"]
        assert mine.module_wiring(kind, name)["entry"]["class"] == cls

    # A second copy has another name and still means the same class.
    again = mine.take_module_copy(theirs, "outputs", "door_output")["name"]
    assert again != "door_output" and shown(mine, "outputs", again) == "DoorOutput"

    # A new class name in the form reaches the right class, and the manifest.
    form = theirs.load_module("outputs", "door_output")["form"]
    draft = {"mode": "simple", "form": {**form, "class_name": "GateOutput"}}
    view = theirs.view_module("outputs", "door_output", draft)
    assert view["form"]["class_name"] == "GateOutput"
    draft["raw_source"] = view["raw_source"]
    saved = theirs.save_module("outputs", "door_output", draft)
    assert saved["form"]["class_name"] == "GateOutput"
    assert doors.read_text("utf-8") == DOORS.replace("DoorOutput", "GateOutput")
    assert check_module(theirs, "outputs", "door_output")["ok"]
    assert shown(theirs, "inputs", "door_input") == "DoorInput"
    assert "# both ways" in (theirs.root_path / "kohaku.yaml").read_text("utf-8")

    # A deleted copy leaves nothing behind that names its class.
    mine.delete_module("outputs", again)
    manifest = (mine.root_path / "kohaku.yaml").read_text("utf-8")
    assert again not in manifest and "door_output" in manifest
