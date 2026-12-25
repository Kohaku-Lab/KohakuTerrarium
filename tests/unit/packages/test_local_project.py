"""The local project: the package with the empty name, referenced as ``@/...``."""

import json
from pathlib import Path

import pytest

from kohakuterrarium.cli.packages.packages import list_cli
from kohakuterrarium.errors import PackageError
from kohakuterrarium.packages import locations
from kohakuterrarium.packages.install import uninstall_package, update_package
from kohakuterrarium.packages.locations import (
    ensure_local_project,
    get_package_root,
    project_dir,
)
from kohakuterrarium.packages.walk import list_packages
from kohakuterrarium.studio.catalog.packages.scan import (
    scan_catalog,
    scan_creatures_in_dirs,
    scan_terrariums_in_dirs,
    to_ref,
)


def _thing(root: Path, folder: str, name: str, config: str) -> None:
    (root / folder / name).mkdir(parents=True)
    text = f"name: {name}\ndescription: Helps\n"
    (root / folder / name / config).write_text(text, encoding="utf-8")


def test_it_is_made_once_and_keeps_what_the_user_wrote(packages, tmp_path, monkeypatch):
    assert get_package_root("") is get_package_root("  ") is None
    root = ensure_local_project()
    assert root == project_dir() == packages.parent / "project"
    assert get_package_root("") == root
    assert {p.name for p in root.iterdir()} >= {"creatures", "terrariums", "modules"}
    manifest = root / "kohaku.yaml"
    assert "name: local" in manifest.read_text(encoding="utf-8")
    manifest.write_text("name: mine\n", encoding="utf-8")
    ensure_local_project()
    assert manifest.read_text(encoding="utf-8") == "name: mine\n"
    monkeypatch.setattr(locations, "PROJECT_DIR", tmp_path / "elsewhere")
    assert project_dir() == tmp_path / "elsewhere"


def test_it_is_listed_last_with_what_its_folders_hold(packages, capsys):
    (packages / "biome").mkdir()
    (packages / "biome" / "kohaku.yaml").write_text(json.dumps({"version": "2.0.0"}))
    root = ensure_local_project()
    _thing(root, "creatures", "helper", "config.yaml")
    _thing(root, "terrariums", "team", "terrarium.yaml")
    (root / "creatures" / "not-a-creature").mkdir()

    biome, local = list_packages()
    assert (biome["name"], biome["local"]) == ("biome", False)
    assert (local["name"], local["local"], local["editable"]) == ("", True, True)
    assert local["creatures"] == [{"name": "helper", "path": "creatures/helper"}]
    assert local["terrariums"] == [{"name": "team", "path": "terrariums/team"}]
    list_cli(str(packages / "no-agents"))
    lines = capsys.readouterr().out.splitlines()
    assert lines[lines.index(f"    {root}") - 1] == "  Local project v0.1.0"
    assert "  biome v2.0.0" in lines

    [helper] = [c for c in scan_creatures_in_dirs([]) if c["name"] == "helper"]
    assert (helper["path"], helper["description"]) == ("@/creatures/helper", "Helps")
    assert "@/terrariums/team" in [t["path"] for t in scan_terrariums_in_dirs([])]
    assert {e.name: e.source for e in scan_catalog()}["helper"] == "project"

    # what its manifest names goes before what lies in the folders
    (root / "kohaku.yaml").write_text(json.dumps({"creatures": [{"name": "b"}]}))
    assert list_packages()[-1]["creatures"] == [{"name": "b"}]


def test_it_can_neither_be_removed_nor_updated(packages):
    (packages / "biome").mkdir()
    ensure_local_project()
    with pytest.raises(PackageError, match="cannot be uninstalled"):
        uninstall_package("")
    with pytest.raises(PackageError, match="cannot be updated"):
        update_package("")
    assert (packages / "biome").is_dir() and project_dir().is_dir()


@pytest.mark.parametrize(
    "path, reference",
    [
        ("/x/project", "@"),
        ("/x/project/modules/a.py", "@/modules/a.py"),
        ("/x/project/vendor/b", "@vendor/b"),
        ("/y/c", str(Path("/y/c"))),
    ],
)
def test_a_path_is_written_with_the_nearest_package(path, reference):
    roots = {"/x/project": "", "/x/project/vendor": "vendor"}
    roots = {str(Path(root).resolve()): name for root, name in roots.items()}
    assert to_ref(Path(path), roots) == reference
