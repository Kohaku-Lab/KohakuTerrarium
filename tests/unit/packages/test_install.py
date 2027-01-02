"""What an install or an uninstall refuses, and what it never touches.

Versions and updates are in ``test_update_package.py``; local folders, links and
removal in ``tests/integration/packages/test_packages.py``.
"""

import json

import pytest

from kohakuterrarium.errors import PackageError
from kohakuterrarium.packages import install, locations
from kohakuterrarium.packages.install import (
    ensure,
    install_package,
    install_package_spec,
    uninstall_package,
)
from kohakuterrarium.packages.installed.record import installs_again
from kohakuterrarium.packages.marketplace.types import MarketplaceNotFoundError

INFO = ".kt_install_info.json"


def _package_at(folder, name):
    folder.mkdir(parents=True)
    (folder / "kohaku.yaml").write_text(f"name: {name}\nversion: '1.0'\n")
    (folder / "work.py").write_text("my work")
    return folder


def test_a_failed_clone_leaves_the_linked_package(packages, tmp_path):
    source = _package_at(tmp_path / "walker", "walker")
    install_package(str(source), editable=True)
    with pytest.raises(Exception, match="(?i)clone|repository"):
        install_package((tmp_path / "gone" / "walker.git").as_uri())
    assert locations.get_package_root("walker") == source.resolve()


@pytest.mark.parametrize("editable", [True, False])
@pytest.mark.parametrize("part", ["", "inner"])
def test_a_package_made_in_the_packages_folder_is_kept(packages, editable, part):
    source = _package_at(packages / "mine" / part, part or "mine")
    install_package(str(source), editable=editable, name_override="mine")
    assert (locations.get_package_root("mine") / "work.py").read_text() == "my work"


@pytest.mark.parametrize("name", ["..", ".", "../other", "a/../.."])
def test_a_manifest_cannot_name_a_folder_outside(packages, tmp_path, name):
    """Installing replaces the folder of that name: here the user's own files."""
    source = _package_at(tmp_path / "from", name)
    other = _package_at(tmp_path / "other", "other")
    (packages / "a").mkdir()
    for editable in (False, True):
        with pytest.raises(PackageError):
            install_package(str(source), editable=editable)
    assert (other / "work.py").read_text() == "my work"
    assert [path.name for path in packages.iterdir()] == ["a"]


@pytest.mark.parametrize(
    "name", ["..", ".", "../beside", "..\\beside", ".. ", "...", "C:", "in/side"]
)
def test_a_path_is_no_package(packages, name):
    """A reference such as ``@../x`` would read any folder beside the packages."""
    (packages / "in" / "side").mkdir(parents=True)
    (packages.parent / "beside").mkdir()
    assert locations.get_package_root(name) is None


@pytest.mark.parametrize("named", [".", "..", "./mine", "absolute", ""])
def test_only_what_lies_in_the_packages_folder_is_uninstalled(
    packages, tmp_path, monkeypatch, named
):
    installed = _package_at(packages / "walker", "walker")
    mine = _package_at(tmp_path / "mine", "mine")
    monkeypatch.chdir(tmp_path)
    if named:
        assert not uninstall_package(str(mine) if named == "absolute" else named)
    else:
        with pytest.raises(PackageError, match="local project"):
            uninstall_package(named)
    assert (mine / "work.py").is_file() and (installed / "work.py").is_file()


def test_what_cannot_be_installed_is_said(packages, tmp_path, monkeypatch):
    def nobody(spec, **_):
        raise MarketplaceNotFoundError(f"no {spec}")

    monkeypatch.setattr(install.marketplace, "resolve_sync", nobody)
    with pytest.raises(ValueError, match="Cannot install from"):
        install_package(str(tmp_path / "nowhere"))
    with pytest.raises(ValueError, match="editable"):
        install_package_spec("@walker", editable=True)
    with pytest.raises(MarketplaceNotFoundError):
        install_package_spec("@walker")
    with pytest.raises(MarketplaceNotFoundError, match="kt install @walker$"):
        install_package_spec("@walker/creatures/general")
    with pytest.raises(PackageError, match="deps policy"):
        ensure("@walker", deps="sometimes")
    assert uninstall_package("walker") is False


def test_what_is_installed_is_not_asked_for_again(packages, monkeypatch, tmp_path):
    asked = []
    monkeypatch.setattr(
        install,
        "install_package_spec",
        lambda spec, *, deps: asked.append((spec, deps)) or "new",
    )
    (packages / "walker").mkdir()
    folder = tmp_path / "source"
    folder.mkdir()
    (folder / "kohaku.yaml").write_text("name: walker")
    for spec in ("@walker@v9", "https://x/walker.git", "@walker/creatures/a", folder):
        assert ensure(str(spec)) == "walker"
    assert not asked
    assert ensure("@other", deps="never") == "new"
    assert asked == [("@other", "never")]


@pytest.mark.parametrize(
    "info, words",
    [
        ({"spec": "@fork/walker@v1", "version": "v2"}, "@fork/walker@v2"),
        ({"spec": "@walker", "version": None}, "@walker"),
        (
            {"source": "https://me:secret@host.test:8443/a/walker.git?key=1"},
            "https://host.test:8443/a/walker.git",
        ),
        ({}, ""),
    ],
)
def test_the_words_that_install_it_elsewhere_carry_no_login(packages, info, words):
    (packages / "walker").mkdir()
    (packages / "walker" / INFO).write_text(json.dumps(info))
    assert installs_again("walker") == words
