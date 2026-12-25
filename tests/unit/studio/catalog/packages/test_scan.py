"""Which creatures and terrariums are there, and by what name each one is opened."""

import pytest

from kohakuterrarium.packages.locations import packages_dir
from kohakuterrarium.packages.resolve import resolve_package_path
from kohakuterrarium.packages.walk import manifest_entry_rel_path
from kohakuterrarium.studio.catalog.packages import scan


@pytest.fixture(autouse=True)
def place(tmp_path, monkeypatch):
    """An empty working folder, and nothing remembered of an earlier look."""
    (tmp_path / "work").mkdir()
    monkeypatch.chdir(tmp_path / "work")
    scan.invalidate_scan_caches()
    yield tmp_path / "work"
    scan.invalidate_scan_caches()


def _write(folder, text: str, file: str = "config.yaml"):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / file).write_text(text, encoding="utf-8")
    return folder


def _package(name: str, manifest: str):
    return _write(packages_dir() / name, f"name: {name}\n{manifest}", "kohaku.yaml")


def test_a_worker_offers_its_packages_and_its_own_folders(tmp_path, monkeypatch):
    home = tmp_path / "home"
    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setenv("KT_CONFIG_DIR", str(home))
    monkeypatch.chdir(project)
    extra = tmp_path / "extra"
    monkeypatch.setenv("KT_CREATURES_DIRS", str(extra))
    package = home / "packages" / "worker-biome"
    for root, name in (
        (package / "creatures", "packaged"),
        (project / "creatures", "local"),
        (project / "agents", "legacy"),
        (extra, "custom"),
    ):
        directory = root / name
        directory.mkdir(parents=True)
        (directory / "config.yaml").write_text(f"name: {name}\n", encoding="utf-8")
    (package / "kohaku.yaml").write_text(
        "name: worker-biome\nversion: 1.0.0\ncreatures: [packaged]\n",
        encoding="utf-8",
    )
    found = {entry["name"]: entry["path"] for entry in scan.scan_worker_creatures()}
    assert found == {
        "packaged": "@worker-biome/creatures/packaged",
        "local": str(project / "creatures" / "local"),
        "legacy": str(project / "agents" / "legacy"),
        "custom": str(extra / "custom"),
    }


@pytest.mark.parametrize(
    "entry, path",
    [
        ({"name": "x", "path": "creatures/elsewhere"}, "creatures/elsewhere"),
        ({"name": "researcher"}, "creatures/researcher"),
        ("creatures/tiny", "creatures/tiny"),
        ("tiny", "creatures/tiny"),
        ({}, None),
        ({"path": ""}, None),
        ({"name": ""}, None),
        ("", None),
        (None, None),
        (42, None),
    ],
)
def test_where_an_entry_of_a_manifest_leads(entry, path):
    assert manifest_entry_rel_path(entry, "creatures") == path


def test_a_name_leads_back_to_the_package_it_is_from(tmp_path):
    outer, inner = tmp_path / "pkg", tmp_path / "pkg" / "vendor" / "inner"
    beside = tmp_path / "pkg-more"
    named = {str(outer): "outer", str(inner): "inner", str(beside): "more"}
    for roots in (named, dict(reversed(named.items()))):
        found = [
            scan.to_ref(path / "creatures" / "x", roots)
            for path in (outer, inner, beside, tmp_path / "else")
        ]
        assert found == [
            "@outer/creatures/x",
            "@inner/creatures/x",
            "@more/creatures/x",
            str(tmp_path / "else" / "creatures" / "x"),
        ]
        assert scan.to_ref(outer, roots) == "@outer"


def test_every_listed_creature_can_be_opened_by_its_name(place):
    for name in ("kt-biome", "kt-biome-extended"):
        root = _package(name, "creatures: [swe, {name: ghost}, 42]\n")
        _write(root / "creatures" / "swe", f"name: {name}-swe\n")
        _write(root / "creatures" / "swe" / "prompts", "", "system.md")
    _package("teams", "terrariums:\n  - {name: team, description: Two of them}\n")
    _write(
        packages_dir() / "teams" / "terrariums" / "team",
        "name: team\ncreatures: [{name: a}]\n",
        "terrarium.yml",
    )
    # The folder of a package given again as an own folder counts once.
    again = [packages_dir() / "kt-biome" / "creatures", place / "none"]
    own = _write(place / "own" / "alice", "description: Mine\n", "config.yml").parent
    _write(own / "no-config", "", "notes.txt")

    creatures = scan.scan_creatures_in_dirs([*again, own])
    assert {row["name"]: row["path"] for row in creatures} == {
        "kt-biome-swe": "@kt-biome/creatures/swe",
        "kt-biome-extended-swe": "@kt-biome-extended/creatures/swe",
        "alice": str(own / "alice"),
    }
    [team] = scan.scan_terrariums_in_dirs([])
    assert (team["path"], team["description"]) == (
        "@teams/terrariums/team",
        "Two of them",
    )
    for row in (*creatures[:2], team):
        assert resolve_package_path(row["path"]).is_dir()


def test_the_whole_catalog(place):
    root = _package(
        "pkg", "creatures: [{name: shorty}, creatures/other, 42]\nterrariums: [t]\n"
    )
    _write(root / "creatures" / "shorty", "name: shorty\ntools: [{name: bash}]\n")
    _write(root / "creatures" / "other", "name: other\ndescription: From the file.\n")
    _write(root / "terrariums" / "t", "terrarium: {name: t}\n", "terrarium.yaml")
    _write(place / "creatures" / "alice", "name: alice\nbase_config: '@ghost/x'\n")
    _write(place / "creatures" / "broken", ": not : yaml :\n")
    _write(
        place / "terrariums" / "two",
        "name: two\ncreatures: [{name: a}, {name: b}]\n",
        "terrarium.yml",
    )
    rows = {entry.name: entry for entry in scan.scan_catalog()}
    assert {name: (row.type, row.source) for name, row in rows.items()} == {
        "shorty": ("creature", "pkg"),
        "other": ("creature", "pkg"),
        "t": ("terrarium", "pkg"),
        "alice": ("creature", "local"),
        "two": ("terrarium", "local"),
    }
    assert rows["shorty"].as_registry_dict()["tools"] == ["bash"]
    assert rows["other"].description == "From the file."
    assert rows["two"].as_registry_dict()["creatures"] == ["a", "b"]


def test_a_creature_is_listed_with_what_its_base_gives_it(place):
    _write(
        place / "creatures" / "elder", "name: elder\nmodel: m\ntools: [{name: read}]\n"
    )
    _write(
        place / "creatures" / "young",
        "name: young\ndescription: Writes.\nbase_config: ../elder\ntools: [{name: write}]\n",
    )
    [young] = [one for one in scan.scan_catalog() if one.name == "young"]
    assert (young.description, young.model) == ("Writes.", "m")
    assert set(young.tools) == {"read", "write"}
