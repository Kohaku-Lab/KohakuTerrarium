"""A folder of creatures and modules: reading, saving, and staying inside it."""

import pytest

from kohakuterrarium.studio.editors.module_check import check_module
from kohakuterrarium.studio.editors.workspace.fs import LocalWorkspace


@pytest.fixture
def workspace(tmp_path):
    return LocalWorkspace.open(tmp_path)


def test_what_of_a_folder_is_a_creature_or_a_module(tmp_path, workspace):
    assert workspace.list_creatures() == workspace.list_modules("tools") == []
    for file, text in {
        "creatures/alice/config.yaml": "name: alice",
        "creatures/bob/config.yml": "name: bob",
        "creatures/broken/config.yaml": ":\n: bad yaml",
        "creatures/lonely/notes.txt": "",
        "creatures/file.txt": "x",
        "modules/tools/a.py": "",
        "modules/tools/b.yaml": "",
        "modules/tools/a.schema.json": "[]",
        "modules/tools/skip.txt": "",
    }.items():
        (tmp_path / file).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / file).write_text(text)
    rows = {row["name"]: "error" in row for row in workspace.list_creatures()}
    assert rows == {"alice": False, "bob": False, "broken": True}
    assert [m["name"] for m in workspace.list_modules("tools")] == ["a", "b"]


def test_a_saved_creature_keeps_what_the_page_does_not_show(tmp_path, workspace):
    folder = tmp_path / "creatures" / "alice"
    tables = {
        "subagent_models": {"explore": "fast"},
        "child_models": {"default": "fast", "@pkg/worker": "strong"},
    }
    workspace.save_creature("alice", {"config": {"name": "alice", **tables}})
    draft = workspace.load_creature("alice")["config"]
    workspace.save_creature("alice", {"config": {**draft, "llm": "main"}})
    saved = workspace.load_creature("alice")["config"]
    assert saved == {"name": "alice", **tables, "llm": "main"}

    workspace.write_prompt("alice", "prompts/system.md", "hello")
    (folder / "prompts" / "user.txt").write_text("user")
    (folder / "prompts" / "skip.bin").write_bytes(b"x")
    assert workspace.load_creature("alice")["prompts"] == {
        "prompts/system.md": "hello",
        "prompts/user.txt": "user",
    }


@pytest.mark.parametrize(
    "act",
    [
        lambda ws: ws.load_creature("ghost"),
        lambda ws: ws.delete_creature("ghost"),
        lambda ws: ws.read_prompt("ghost", "system.md"),
        lambda ws: ws.load_module("tools", "ghost"),
        lambda ws: ws.load_module_doc("tools", "ghost"),
        lambda ws: ws.save_module_doc("tools", "ghost", "doc"),
        lambda ws: ws.sync_manifest("tools", "ghost"),
        lambda ws: check_module(ws, "tools", "ghost"),
    ],
)
def test_what_is_not_there_is_not_found(workspace, act):
    with pytest.raises(FileNotFoundError):
        act(workspace)


@pytest.mark.parametrize(
    "act",
    [
        lambda ws: ws.write_prompt("alice", "../../stolen.md", "x"),
        lambda ws: ws.write_prompt("..", "stolen.md", "x"),
        lambda ws: ws.scaffold_module("tools", "../stolen", None),
        lambda ws: ws.save_creature("../stolen", {"config": {"name": "x"}}),
    ],
)
def test_nothing_is_written_outside_the_place_it_belongs_to(tmp_path, workspace, act):
    with pytest.raises(ValueError):
        act(workspace)
    assert not list(tmp_path.rglob("*stolen*"))


@pytest.mark.parametrize("path", ["../../secret.md", "../bob/system.md"])
def test_no_prompt_is_read_outside_its_creature(tmp_path, workspace, path):
    (tmp_path / "secret.md").write_text("secret")
    workspace.write_prompt("bob", "system.md", "of bob")
    workspace.write_prompt("alice", "system.md", "of alice")
    with pytest.raises(ValueError):
        workspace.read_prompt("alice", path)
