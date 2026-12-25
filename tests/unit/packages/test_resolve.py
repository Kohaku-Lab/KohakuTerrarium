"""Where a reference with ``@`` leads, and what the packages of a KT offer."""

import json
import sys
from pathlib import Path

import pytest

import kohakuterrarium.packages as public
from kohakuterrarium.errors import (
    PackageNotInstalledError,
    PackagePathNotFoundError,
    PackageRefError,
)
from kohakuterrarium.packages import locations
from kohakuterrarium.packages.locations import (
    find_package_root_for_path,
    get_package_root,
    read_link,
    write_link,
)
from kohakuterrarium.packages.resolve import (
    ensure_module_importable,
    package_for_module,
    resolve_any_path,
    resolve_package_io,
    resolve_package_path,
    resolve_package_tool,
    resolve_package_trigger,
)
from kohakuterrarium.packages.slots.slots import (
    iter_package_chat_app_entries,
    iter_package_llm_backend_entries,
    iter_package_user_command_entries,
    list_package_commands,
    list_package_prompts,
    list_package_skills,
    resolve_package_command,
    resolve_package_prompt,
    resolve_package_skills,
)


def _package(packages, name, **slots):
    folder = packages / name
    folder.mkdir()
    (folder / "kohaku.yaml").write_text(json.dumps({"name": name, **slots}))
    return folder


@pytest.mark.parametrize(
    "reference, error",
    [
        ("biome/creatures", PackageRefError),
        ("@ghost/anything", PackageNotInstalledError),
        ("@/creatures", PackageNotInstalledError),
        ("@biome/missing", PackagePathNotFoundError),
        ("@biome/../sibling", PackageRefError),
        ("@biome/creatures/../../sibling", PackageRefError),
    ],
)
def test_a_reference_that_leads_nowhere_or_out_of_its_package(
    packages, reference, error
):
    (packages / "biome" / "creatures").mkdir(parents=True)
    (packages / "sibling").mkdir()
    with pytest.raises(error):
        resolve_package_path(reference)
    # callers from before the typed errors catch these
    assert issubclass(error, (FileNotFoundError, ValueError))


def test_a_reference_inside_its_package_and_a_plain_path(packages):
    creatures = packages / "biome" / "creatures"
    creatures.mkdir(parents=True)
    assert resolve_package_path("@biome/creatures/../creatures") == creatures.resolve()
    assert resolve_any_path("@biome/creatures") == creatures.resolve()
    assert resolve_any_path("not/here") == Path("not/here")
    assert resolve_any_path("~/somewhere") == Path.home() / "somewhere"


def test_the_local_project_is_the_package_without_a_name(packages):
    root = locations.ensure_local_project()
    for reference in ("@", "@/creatures", "@ /creatures"):
        inside = reference.partition("/")[2]
        assert resolve_package_path(reference) == root / inside
    (packages / "biome").mkdir()
    with pytest.raises(PackageRefError, match="escapes"):
        resolve_package_path("@/../packages/biome")


def test_the_users_folder_of_packages(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "home"))
    assert locations.packages_dir() == tmp_path / "home" / "packages"
    assert not locations.packages_dir().exists()


def test_a_linked_folder_goes_before_a_copy_and_a_lost_one_is_none(packages, tmp_path):
    own = tmp_path / "own"
    own.mkdir()
    (packages / "walker").mkdir()
    write_link("walker", own)
    write_link("ghost", tmp_path / "gone")
    assert get_package_root("walker") == own
    assert read_link("ghost") is None and get_package_root("ghost") is None


def test_the_package_a_file_belongs_to(tmp_path):
    root = tmp_path / "package"
    (root / "creatures" / "swe").mkdir(parents=True)
    (root / "kohaku.yml").write_text("name: p")
    config = root / "creatures" / "swe" / "config.yaml"
    config.write_text("name: swe")
    assert find_package_root_for_path(config) == root.resolve()
    assert find_package_root_for_path(tmp_path) is None


def test_the_package_that_holds_a_module(packages, monkeypatch):
    (packages / "kt-demo" / "kt_demo").mkdir(parents=True)
    (packages / "solo").mkdir()
    (packages / "solo" / "solo_tool.py").write_text("")
    assert package_for_module("kt_demo.tools.search") == "kt-demo"
    assert package_for_module("solo_tool") == "solo"
    assert package_for_module("other.mod") is package_for_module("") is None
    monkeypatch.setattr(sys, "path", list(sys.path))
    assert ensure_module_importable("kt_demo.x")
    assert str((packages / "kt-demo").resolve()) in sys.path
    assert not ensure_module_importable("nobody.x")


def test_broken_entries_do_not_hide_the_others(packages):
    whole = {"module": "m", "class_name": "C", "path": "a.md"}
    junk = ["junk", {"module": "without a name"}, {"name": "without the rest"}]
    entries = [*junk, {"name": "good", **whole}]
    kinds = ("tools", "io", "triggers", "skills", "commands", "user_commands")
    slots = {kind: entries for kind in (*kinds, "llm_backends", "chat_apps", "prompts")}
    folder = _package(packages, "p", **slots)
    (folder / "a.md").write_text("a")

    assert resolve_package_tool("good") == ("m", "C")
    for resolve in (resolve_package_tool, resolve_package_io, resolve_package_trigger):
        assert resolve("without the rest") is resolve("ghost") is None
    assert resolve_package_command("good")["module"] == "m"
    named = {"without the rest", "good"}
    assert set(list_package_skills()) == set(list_package_commands()) == named
    assert len(resolve_package_skills("p")) == 3
    for listing in (
        iter_package_llm_backend_entries,
        iter_package_chat_app_entries,
        iter_package_user_command_entries,
    ):
        assert {(owner, entry["name"]) for owner, entry in listing()} == {
            ("p", name) for name in named
        }
    assert list_package_prompts() == {"good": (folder / "a.md").resolve()}
    assert resolve_package_prompt("without the rest") is None


def test_a_fragment_of_a_prompt_by_either_word(packages):
    folder = _package(
        packages,
        "a",
        templates=[{"name": "x", "path": "x.md"}, {"name": "gone", "path": "g"}],
    )
    (folder / "x.md").write_text("x")
    assert resolve_package_prompt("x") == (folder / "x.md").resolve()
    assert resolve_package_prompt("gone") is None
    other = _package(packages, "b", prompts=[{"name": "x", "path": "x.md"}])
    (other / "x.md").write_text("x")
    with pytest.raises(ValueError, match="prompt fragment 'x'"):
        list_package_prompts()


def test_a_name_two_packages_use_names_both(packages):
    entry = {"name": "twice", "module": "m", "class": "C"}
    _package(packages, "pkg-a", io=[entry], skills=[entry])
    _package(packages, "pkg-b", io=[entry], skills=[entry])
    for ask in (lambda: resolve_package_io("twice"), list_package_skills):
        with pytest.raises(ValueError, match="pkg-a.*pkg-b"):
            ask()


def test_every_name_the_public_module_promises_exists():
    assert all(getattr(public, name) is not None for name in public.__all__)
    assert set(public.__all__) <= set(dir(public))
    with pytest.raises(AttributeError):
        public.nonexistent
