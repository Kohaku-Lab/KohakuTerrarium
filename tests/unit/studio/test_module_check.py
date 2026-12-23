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
        ("class Rope:\n    pass\n" + BELL, False),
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
