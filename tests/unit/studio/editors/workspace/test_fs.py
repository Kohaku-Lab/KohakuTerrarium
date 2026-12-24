"""A folder of creatures and modules: reading, saving, and staying inside it."""

import pytest

from kohakuterrarium.studio.editors.workspace.fs import LocalWorkspace


@pytest.fixture
def workspace(tmp_path):
    return LocalWorkspace.open(tmp_path)


def test_only_a_folder_is_opened(tmp_path):
    with pytest.raises(FileNotFoundError):
        LocalWorkspace.open(tmp_path / "ghost")
    (tmp_path / "x.txt").write_text("x")
    with pytest.raises(NotADirectoryError):
        LocalWorkspace.open(tmp_path / "x.txt")


def test_the_creatures_of_a_folder(tmp_path, workspace):
    assert workspace.list_creatures() == []
    for name, file, text in [
        ("alice", "config.yaml", "name: alice\ndescription: d"),
        ("bob", "config.yml", "name: bob"),
        ("broken", "config.yaml", ":\n: bad yaml"),
        ("lonely", "notes.txt", ""),
    ]:
        (tmp_path / "creatures" / name).mkdir(parents=True)
        (tmp_path / "creatures" / name / file).write_text(text)
    (tmp_path / "creatures" / "file.txt").write_text("x")
    rows = {row["name"]: row for row in workspace.list_creatures()}
    assert sorted(rows) == ["alice", "bob", "broken"]
    assert rows["alice"]["description"] == "d"
    assert "error" in rows["broken"] and "error" not in rows["alice"]
    assert "第 2 行" in rows["broken"]["said"]["zh-TW"] and "said" not in rows["alice"]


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
    assert workspace.read_prompt("alice", "prompts/system.md") == "hello"
    (folder / "prompts" / "user.txt").write_text("user")
    (folder / "prompts" / "skip.bin").write_bytes(b"x")
    assert workspace.load_creature("alice")["prompts"] == {
        "prompts/system.md": "hello",
        "prompts/user.txt": "user",
    }


def test_the_modules_of_a_folder(tmp_path, workspace):
    assert workspace.list_modules("tools") == []
    folder = tmp_path / "modules" / "tools"
    folder.mkdir(parents=True)
    for name in ("a.py", "b.yaml", "c.yml", "skip.txt"):
        (folder / name).write_text("")
    assert sorted(m["name"] for m in workspace.list_modules("tools")) == ["a", "b", "c"]
    with pytest.raises(ValueError):
        workspace.module_kind_dir("garbage")


def test_a_module_from_its_start_to_its_end(workspace):
    workspace.scaffold_module("tools", "modx", None)
    form = {"tool_name": "modx", "description": "New words."}
    save = {"mode": "simple", "form": form, "execute_body": "return None"}
    workspace.save_module("tools", "modx", save)
    assert workspace.load_module("tools", "modx")["form"]["description"] == "New words."
    workspace.save_module_doc("tools", "modx", "## Doc")
    assert workspace.load_module_doc("tools", "modx")["content"] == "## Doc"
    assert workspace.sync_manifest("tools", "modx")["added"] is True
    workspace.delete_module("tools", "modx")
    with pytest.raises(FileNotFoundError):
        workspace.load_module("tools", "modx")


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
