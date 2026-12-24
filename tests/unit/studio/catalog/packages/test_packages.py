"""Installing, updating and reading packages, as the page and the command do it."""

import pytest

from kohakuterrarium.packages.locations import packages_dir
from kohakuterrarium.studio.catalog.packages import packages, scan
from kohakuterrarium.studio.catalog.spawnable import list_spawnable_creatures
from kohakuterrarium.studio.editors.workspace.fs import LocalWorkspace


@pytest.fixture
def source(tmp_path):
    """The folder of a package with one creature."""
    creature = tmp_path / "source" / "creatures" / "bob"
    creature.mkdir(parents=True)
    (creature / "config.yaml").write_text("name: bob\n")
    (tmp_path / "source" / "kohaku.yaml").write_text(
        "name: demo\ncreatures: [{name: bob, description: Builds.}]\n"
    )
    return tmp_path / "source"


@pytest.mark.parametrize(
    "said, name",
    [(" ", ""), ("demo", "demo"), ("@demo", "demo"), ("@demo/creatures/x", "demo")],
)
def test_the_package_that_is_meant(said, name):
    assert packages.normalize_package_name(said) == name


@pytest.mark.parametrize("editable", [False, True])
def test_a_package_is_offered_from_its_install_to_its_removal(source, editable):
    def offered():
        return [row["name"] for row in scan.scan_creatures_in_dirs([])]

    assert offered() == []
    assert packages.install_package_op(str(source), editable=editable) == "demo"
    assert offered() == ["bob"]
    assert list_spawnable_creatures() == [
        {
            "ref": "@demo/creatures/bob",
            "name": "bob",
            "description": "Builds.",
            "source": "package",
        }
    ]
    code, told = packages.update_package_op("demo")
    assert code == 0 and told.startswith("Skipped")
    code, _, updated, skipped = packages.update_all_packages_op()
    assert (code, updated, skipped) == (0, 0, 1)
    removed = [packages.uninstall_package_op("demo") for _ in range(2)]
    assert removed == [True, False]
    assert offered() == [] and source.is_dir()
    assert packages.update_package_op("demo")[0] == 1


def test_an_update_that_fails_is_no_success_and_stops_no_other(monkeypatch):
    for name in ("bad", "same", "new"):
        (packages_dir() / name / ".git").mkdir(parents=True)
        (packages_dir() / name / "kohaku.yaml").write_text(f"name: {name}\n")
    commits = {"bad": "1", "same": "1", "new": "1"}

    def update(name, report):
        if name == "bad":
            raise RuntimeError("no network")
        commits[name] = {"same": "1", "new": "2"}[name]

    monkeypatch.setattr(packages, "update_package", update)
    monkeypatch.setattr(packages, "head_commit", lambda path: commits[path.name])
    code, told, updated, skipped = packages.update_all_packages_op()
    assert (code, updated, skipped) == (1, 1, 1)
    assert any("bad" in line and "no network" in line for line in told)


def test_a_creature_of_the_own_folder_is_offered_too(tmp_path):
    workspace = LocalWorkspace.open(tmp_path)
    workspace.save_creature("alice", {"config": {"name": "alice"}})
    [row] = list_spawnable_creatures(workspace)
    assert (row["name"], row["source"]) == ("alice", "workspace")


@pytest.mark.parametrize(
    "file, text, code, told",
    [
        (
            "config.yml",
            "tools: [bash, {name: shell}]\nsubagents: [{name: explorer}, simple]\n",
            0,
            {"tools": ["bash", "shell"], "subagents": ["explorer", "simple"]},
        ),
        ("config.yaml", "x: [", 1, "Error reading config"),
        ("other.txt", "", 1, "No config.yaml found"),
        (None, "", 1, "not found"),
    ],
)
def test_what_is_told_about_a_creature(tmp_path, file, text, code, told):
    folder = tmp_path / "alice"
    if file:
        folder.mkdir()
        (folder / file).write_text(text)
    found, payload = packages.load_agent_info(str(folder))
    assert found == code
    if code:
        assert told in payload
    else:
        assert {**payload, **told} == payload and payload["name"] == "alice"


def test_the_file_that_is_opened_for_editing(source):
    packages.install_package_op(str(source))
    (packages_dir() / "demo" / "notes.md").write_text("x")
    for target, file in (
        ("@demo/creatures/bob", "config.yaml"),
        ("demo/creatures/bob", "config.yaml"),
        ("@demo/notes.md", "notes.md"),
    ):
        code, path = packages.resolve_edit_target(target)
        assert (code, path.name) == (0, file)
    for target in ("@ghost/x", "@demo/creatures"):
        assert packages.resolve_edit_target(target)[0] == 1
