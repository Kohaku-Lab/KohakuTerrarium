"""Installing and updating from a repository: what is replaced, refused and kept.

Local folders, links and removal are in ``tests/integration/test_packages.py``.
"""

import json
from pathlib import Path

import pytest

from kohakuterrarium.errors import PackageError
from kohakuterrarium.packages import install, locations
from kohakuterrarium.packages.install import (
    changes_on_update,
    ensure,
    install_package,
    install_package_spec,
    installs_again,
    note_on_change,
    uninstall_package,
    untried_note,
    update_package,
)
from kohakuterrarium.packages.marketplace.types import (
    MarketplaceEntry,
    MarketplaceNotFoundError,
    MarketplaceVersion,
)
from tests.unit.packages.repository import Origin, version_at

INFO = ".kt_install_info.json"


@pytest.fixture
def origin(tmp_path):
    return Origin(tmp_path)


@pytest.fixture
def market(monkeypatch, origin):
    """The marketplaces, by the address they are asked with; each lists one version."""
    listed = {}

    def resolve(spec):
        if spec not in listed:
            raise MarketplaceNotFoundError(f"no {spec}")
        tag, commit, framework = listed[spec]
        version = MarketplaceVersion(tag=tag, released="2031-01-01", commit=commit)
        alias = spec[1:].split("/")[0] if "/" in spec else "default"
        return (
            MarketplaceEntry(
                name=origin.name,
                repo=origin.url,
                description="",
                tags=(),
                author="",
                license="",
                framework=framework,
                versions=(version,),
                source_alias=alias,
            ),
            version,
        )

    monkeypatch.setattr(install.marketplace, "resolve_sync", resolve)
    monkeypatch.setattr(
        install.marketplace, "has_entry", lambda name: f"@{name}" in listed
    )
    return listed


def _folder(parent, name):
    """A package that is no repository, with work of its user in it."""
    folder = parent / name
    folder.mkdir(parents=True)
    (folder / "kohaku.yaml").write_text(f"name: {name}\nversion: 1.0\n")
    (folder / "work.py").write_text("my work")
    return folder


def _leftovers(packages):
    return [
        p.name for p in packages.iterdir() if ".tmp-" in p.name or ".bak-" in p.name
    ]


def test_a_repository_is_followed_until_somebody_changes_files(packages, origin):
    origin.publish("1.0")
    assert install_package(origin.url) == "walker"
    root = packages / "walker"
    origin.publish("1.1")
    assert update_package("walker") == "walker"
    assert version_at(root) == "1.1"
    origin.publish("1.2")
    assert install_package(origin.url) == "walker", "the same again is an update"
    assert version_at(root) == "1.2"

    assert changes_on_update("walker") == "stop"
    (root / "kohaku.yaml").write_text("name: walker\nversion: mine\n")
    origin.publish("1.3")
    with pytest.raises(PackageError, match="local modifications"):
        update_package("walker")
    assert version_at(root) == "mine"
    assert changes_on_update("absent") == ""


def test_a_package_of_the_marketplace_moves_to_what_that_lists(
    packages, origin, market
):
    first, second = origin.publish("1.0"), origin.publish("2.0")
    # another list has the same name: the package stays with the one it came from
    market["@fork/walker"] = ("v1.0", first, ">=0")
    market["@walker"] = ("v9", second, "")
    assert install_package_spec("@fork/walker") == "walker"
    root = packages / "walker"
    assert version_at(root) == "1.0" and untried_note("walker") == ""
    (root / "mine.txt").write_text("a change")
    update_package("walker")
    assert (root / "mine.txt").exists(), "already the newest"

    market["@fork/walker"] = ("v2.0", second, ">=99")
    assert changes_on_update("walker") == "lost"
    update_package("walker")
    assert version_at(root) == "2.0" and not (root / "mine.txt").exists()
    assert not _leftovers(packages)
    note = untried_note("walker")
    assert "v2.0" in note and ">=99" in note

    market.clear()
    with pytest.raises(PackageError, match="Could not resolve @fork/walker"):
        update_package("walker")
    assert version_at(root) == "2.0"


def test_a_version_that_was_asked_for_stays(packages, origin, market):
    first = origin.publish("1.0", tag=True)
    market["@walker@v1.0"] = ("v1.0", "", "")
    install_package_spec("@walker@v1.0", name_override="mine")
    root = packages / "mine"
    assert version_at(root) == "1.0", "the tag, where the list names no commit"
    second = origin.publish("2.0")
    market["@mine"] = ("v2.0", second, "")
    with pytest.raises(PackageError, match="kt install @mine@<newversion>"):
        update_package("mine")
    market["@walker@v2.0"] = ("v2.0", second, "")
    install_package_spec("@walker@v2.0", name_override="mine")
    assert version_at(root) == "2.0" and first != second


@pytest.mark.parametrize("listed", [True, False])
def test_an_install_without_a_record_of_what_was_asked_for(
    packages, origin, market, listed
):
    first, second = origin.publish("1.0"), origin.publish("2.0")
    install_package(origin.url, ref=first)
    info = packages / "walker" / INFO
    old = json.loads(info.read_text())
    info.write_text(json.dumps({key: old[key] for key in ("source", "ref")}))
    if listed:
        market["@walker"] = ("v2.0", second, "")
        update_package("walker")
        assert version_at(packages / "walker") == "2.0"
    else:
        with pytest.raises(PackageError, match="not a branch"):
            update_package("walker")


@pytest.mark.parametrize("fails", ["clone", "check", "move out", "move in"])
def test_a_failed_replacement_leaves_the_working_install(
    packages, origin, monkeypatch, fails
):
    first, second = origin.publish("1.0"), origin.publish("2.0")
    install_package(origin.url, ref=first)
    root = packages / "walker"
    move = install.replace_file

    def replace(source, target):
        out, into = Path(source) == root, Path(target) == root
        if (out and fails == "move out") or (
            into and fails == "move in" and ".tmp-" in str(source)
        ):
            raise OSError(13, "held by a program")
        return move(source, target)

    def broken(*_):
        raise RuntimeError("no package")

    monkeypatch.setattr(install, "replace_file", replace)
    if fails == "check":
        monkeypatch.setattr(install, "_validate_package", broken)
    with pytest.raises((OSError, RuntimeError)):
        install_package(origin.url, ref="nowhere" if fails == "clone" else second)
    assert version_at(root) == "1.0" and (root / ".git").is_dir()
    assert not _leftovers(packages)


def test_a_failed_clone_leaves_the_linked_package(packages, tmp_path):
    source = _folder(tmp_path, "walker")
    install_package(str(source), editable=True)
    with pytest.raises(RuntimeError):
        install_package((tmp_path / "absent" / "walker.git").as_posix())
    assert locations.get_package_root("walker") == source.resolve()


@pytest.mark.parametrize("editable", [True, False])
def test_a_package_made_in_the_packages_folder_is_kept(packages, editable):
    made = _folder(packages, "mine")
    assert install_package(str(made), editable=editable) == "mine"
    assert (made / "work.py").read_text() == "my work"
    assert locations.get_package_root("mine") == made.resolve()

    inner = _folder(packages / "outer", "inner")
    install_package(str(inner), editable=editable, name_override="outer")
    kept = locations.get_package_root("outer") / "work.py"
    assert kept.read_text() == "my work"


@pytest.mark.parametrize("named", [".", "..", "./mine", "absolute", ""])
def test_only_what_lies_in_the_packages_folder_is_uninstalled(
    packages, tmp_path, monkeypatch, named
):
    installed, mine = _folder(packages, "walker"), _folder(tmp_path, "mine")
    monkeypatch.chdir(tmp_path)
    try:
        assert not uninstall_package(str(mine) if named == "absolute" else named)
    except PackageError:
        assert named == "", "the local project"
    assert (mine / "work.py").is_file() and (installed / "work.py").is_file()


def test_what_cannot_be_installed_or_updated_is_said(packages, tmp_path, market):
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
    with pytest.raises(FileNotFoundError, match="not installed"):
        update_package("walker")
    (packages / "copied").mkdir()
    with pytest.raises(PackageError, match="not a git clone"):
        update_package("copied")
    assert changes_on_update("copied") == ""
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


def test_an_agent_is_told_whose_file_it_changed(packages, tmp_path):
    own = tmp_path / "own"
    own.mkdir()
    for name, info in (("market", {"spec": "@market"}), ("cloned", {})):
        (packages / name / ".git").mkdir(parents=True)
        (packages / name / INFO).write_text(json.dumps(info))
    (packages / "copied").mkdir()
    locations.write_link("linked", own)
    names = ("market", "cloned", "copied")
    said = {name: note_on_change(packages / name / "a.md") for name in names}
    assert all(f"package {name}" in note for name, note in said.items())
    assert [n for n, note in said.items() if "overwrites" in note] == ["market"]
    assert [n for n, note in said.items() if "cannot be updated" in note] == ["cloned"]
    for path in (own / "a.md", packages / "linked.link", tmp_path / "a.md"):
        assert note_on_change(path) == ""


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
