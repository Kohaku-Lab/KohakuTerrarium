"""An installed package gets its next version, and the user's own changes are not lost.

With real git and a real marketplace on a loopback port.
"""

import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.errors import PackageError
from kohakuterrarium.packages import locations
from kohakuterrarium.packages.install import (
    install_package_spec,
    uninstall_package,
    update_package,
)
from kohakuterrarium.packages.installed import place
from kohakuterrarium.packages.installed.record import (
    changes_on_update,
    installs_again,
    note_on_change,
    untried_note,
)
from kohakuterrarium.packages.installed.report import Report
from kohakuterrarium.packages.marketplace import marketplace
from kohakuterrarium.packages.marketplace.types import MarketplaceNotFoundError
from kohakuterrarium.packages.walk import list_packages
from kohakuterrarium.studio.catalog.packages.packages import (
    update_all_packages_op,
    update_and_tell,
)
from tests.helpers.packages.git_tree import Tree
from tests.helpers.packages.market import announce, offers

CONFIG = "creatures/bob/config.yaml"


class _Author:
    """Publishes versions of the package ``plants``, in git and in the marketplace."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        # The name of the repository is not that of the package.
        self.tree = Tree(folder / "plant-shop")
        self.versions: list[dict] = []

    def publish(self, tag: str, framework: str = "", **files: str | None) -> None:
        self.tree.write("kohaku.yaml", f"name: plants\nversion: {tag[1:]}\n")
        for name, text in files.items():
            path = {"config": CONFIG}.get(name, f"{name}.md")
            if text is None:
                (self.tree.root / path).unlink()
            else:
                self.tree.write(path, text)
        self.tree.commit()
        self.tree.git("tag", tag)
        self.versions.insert(0, {"tag": tag, "framework": framework})
        entry = {"name": "plants", "repo": self.address, "versions": self.versions}
        announce(self.folder, [entry])

    @property
    def address(self) -> str:
        return self.tree.root.as_uri()


@pytest.fixture
def author(tmp_path, monkeypatch):
    with offers(tmp_path, []) as address:
        monkeypatch.setenv("KT_MARKETPLACE_SOURCES", address)
        monkeypatch.setenv("KT_MARKETPLACE_CACHE_TTL", "0")
        one = _Author(tmp_path)
        one.publish("v1.0.0", config="name: bob\n", guide="one\n", old="old\n")
        yield one


def _files(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): path.read_text("utf-8")
        for path in root.rglob("*")
        if path.is_file() and ".git" not in path.relative_to(root).parts
    }


def _beside() -> list[str]:
    return sorted(entry.name for entry in locations.packages_dir().iterdir())


@pytest.mark.parametrize("route", ["market", "git"])
def test_an_update_takes_the_changes_of_the_user_along(author, route):
    """Edited files stay where the author left them alone; where both changed one, the
    new version counts and that of the user is kept; a second update finds nothing."""
    name = install_package_spec("@plants" if route == "market" else author.address)
    root = locations.get_package_root("plants")
    assert name == root.name
    assert changes_on_update(name) == "kept"
    (root / CONFIG).write_text("name: mine\n", "utf-8")
    (root / "guide.md").write_text("my guide\n", "utf-8")
    (root / "old.md").write_text("still used\n", "utf-8")
    (root / "notes.md").write_text("my notes\n", "utf-8")

    author.publish("v1.1.0", guide="two\n", old=None, new="new\n")
    report = Report()
    update_package("plants", report=report)
    files = _files(root)
    assert "1.1.0" in files["kohaku.yaml"] and files["new.md"] == "new\n"
    assert (files[CONFIG], files["notes.md"]) == ("name: mine\n", "my notes\n")
    assert files["guide.md"] == "two\n" and "old.md" not in files
    [kept] = (locations.packages_dir().parent / "package-changes" / name).iterdir()
    assert _files(kept) == {"guide.md": "my guide\n", "old.md": "still used\n"}
    stay, aside = report.notes
    assert CONFIG in stay and "notes.md" in stay and "guide.md" not in stay
    assert str(kept) in aside

    code, told, _ = update_and_tell("plants")
    assert code == 0 and told.startswith("Already the newest")
    author.publish("v1.2.0")
    update_package("plants")
    assert _files(root)[CONFIG] == "name: mine\n"
    assert _beside() == [name]


def test_a_clone_without_a_list_of_its_files(author):
    """An older KT kept none: git tells what changed, and nothing of it is lost."""
    name = install_package_spec(author.address)
    root = locations.get_package_root(name)
    record = {"source": author.address, "ref": None}
    (root / ".kt_install_info.json").write_text(json.dumps(record), "utf-8")
    (root / CONFIG).write_text("name: mine\n", "utf-8")
    (root / "notes.md").write_text("my notes\n", "utf-8")
    author.publish("v1.1.0")
    report = Report()
    update_package(name, report=report)
    assert _files(root)["notes.md"] == "my notes\n"
    assert _files(root)[CONFIG] == "name: bob\n"
    [kept] = (locations.packages_dir().parent / "package-changes" / name).iterdir()
    assert _files(kept) == {CONFIG: "name: mine\n"}


@pytest.mark.parametrize("spec", ["@plants@v1.0.0", "{address}@v1.0.0"])
def test_a_version_that_was_asked_for_stays(author, spec):
    author.publish("v1.1.0", guide="two\n")
    spec = spec.format(address=author.address)
    name = install_package_spec(spec)
    root = locations.get_package_root(name)
    assert _files(root)["guide.md"] == "one\n"
    assert installs_again(name) == spec
    with pytest.raises(PackageError, match="pinned version 'v1.0.0'") as refused:
        update_package(name)
    code, told, updated, skipped = update_all_packages_op()
    assert (code, updated, skipped) == (0, 0, 1) and "v1.0.0" in told[0]
    # What it tells to run is what moves it.
    again = str(refused.value).rpartition("kt install ")[2]
    install_package_spec(again.replace("<newversion>", "v1.1.0"))
    assert _files(root)["guide.md"] == "two\n"


def test_a_record_of_an_older_kt_finds_the_marketplace_by_name(author):
    install_package_spec("@plants")
    root = locations.get_package_root("plants")
    record = {"source": author.address, "ref": "v1.0.0"}
    (root / ".kt_install_info.json").write_text(json.dumps(record), "utf-8")
    author.publish("v1.1.0", guide="two\n")
    update_package("plants")
    assert _files(root)["guide.md"] == "two\n"
    # Without the marketplace the clone stands at a commit that nothing moves.
    (root / ".kt_install_info.json").write_text(json.dumps(record), "utf-8")
    announce(author.folder, [])
    with pytest.raises(PackageError, match="not a branch"):
        update_package("plants")


def test_an_update_finds_what_was_published_some_minutes_ago(author, monkeypatch):
    """The stored list is good for an hour, for whoever only looks."""
    monkeypatch.delenv("KT_MARKETPLACE_CACHE_TTL")
    install_package_spec("@plants")
    author.publish("v1.1.0", guide="newer\n")
    later = SimpleNamespace(time=lambda: time.time() + 300)
    monkeypatch.setattr(marketplace, "time", later)
    assert marketplace.resolve_sync("@plants")[1].tag == "v1.0.0"
    update_package("plants")
    root = locations.get_package_root("plants")
    assert _files(root)["guide.md"] == "newer\n"


def test_an_update_asks_the_marketplace_the_package_is_from(author, monkeypatch):
    install_package_spec("@plants")
    root = locations.get_package_root("plants")
    path = root / ".kt_install_info.json"
    record = json.loads(path.read_text("utf-8")) | {"source_alias": "myfork"}
    path.write_text(json.dumps(record), "utf-8")
    author.publish("v1.1.0")
    with pytest.raises(PackageError, match="@myfork/plants"):
        update_package("plants")


@pytest.mark.parametrize("step", ["clone", "content", "swap"])
def test_a_failed_update_leaves_the_package_as_it_was(author, monkeypatch, step):
    install_package_spec("@plants")
    root = locations.get_package_root("plants")
    (root / CONFIG).write_text("name: mine\n", "utf-8")
    was = _files(root)
    author.publish("v1.1.0")
    if step == "clone":
        author.tree.git("tag", "-d", "v1.1.0")
    elif step == "content":
        author.tree.write("kohaku.yaml", "name: [")
        author.tree.commit()
        author.tree.git("tag", "-f", "v1.1.0")
    else:
        move = place.replace_file

        def held(source, target):
            if Path(target) == root and ".tmp-" in Path(source).name:
                raise OSError("held by another program")
            move(source, target)

        monkeypatch.setattr(place, "replace_file", held)
    with pytest.raises((PackageError, RuntimeError, OSError)):
        update_package("plants")
    assert _files(root) == was
    assert _beside() == ["plants"]


def test_a_package_that_another_program_holds_is_not_half_removed(author, monkeypatch):
    install_package_spec("@plants")
    root = locations.get_package_root("plants")
    was = _files(root)
    move = place.replace_file

    def held(source, target):
        raise PermissionError(13, "held by another program")

    monkeypatch.setattr(place, "replace_file", held)
    monkeypatch.setattr(place, "_PAUSE_S", 0)
    with pytest.raises(PermissionError):
        uninstall_package("plants")
    assert _files(root) == was
    monkeypatch.setattr(place, "replace_file", move)
    (root / CONFIG).write_text("name: mine\n", "utf-8")
    report = Report()
    assert uninstall_package("plants", report=report)
    [kept] = (locations.packages_dir().parent / "package-changes" / "plants").iterdir()
    assert _files(kept) == {CONFIG: "name: mine\n"}
    assert str(kept) in report.notes[0]
    assert _beside() == []


def test_a_linked_checkout_is_pulled_where_it_is(author, tmp_path):
    """It is the folder somebody works in: nothing is overwritten or moved there."""
    author.tree.git("clone", "-q", author.address, str(tmp_path / "work"))
    work = tmp_path / "work"
    install_package_spec(str(work), editable=True)
    author.publish("v1.1.0", guide="two\n")
    (work / "guide.md").write_text("half done\n", "utf-8")
    with pytest.raises(PackageError, match="local modifications"):
        update_package("plants")
    assert (work / "guide.md").read_text("utf-8") == "half done\n"
    (work / "guide.md").write_bytes(b"one\n")
    update_package("plants")
    assert (work / "guide.md").read_text("utf-8").strip() == "two"
    assert changes_on_update("plants") == ""


def test_what_has_no_updates(author, tmp_path):
    with pytest.raises(FileNotFoundError):
        update_package("ghost")
    install_package_spec(str(author.tree.root))
    # A copied checkout has its history, a plain folder has none.
    uninstall_package("plants")
    plain = tmp_path / "plain"
    (plain / "creatures").mkdir(parents=True)
    install_package_spec(str(plain))
    assert changes_on_update("plain") == ""
    with pytest.raises(PackageError, match="not a git clone"):
        update_package("plain")
    with pytest.raises(MarketplaceNotFoundError):
        install_package_spec("@nobody")


def test_a_package_that_cannot_be_read_hides_no_other(author):
    """A slip in a manifest somebody edits: it says where, and the rest goes on."""
    install_package_spec(str(author.tree.root), editable=True)
    install_package_spec(str(author.tree.root), name_override="other")
    (author.tree.root / "kohaku.yaml").write_text("name: plants\nversion: [\n")
    found = {package["name"]: package for package in list_packages()}
    assert found["other"]["problem"] == ""
    assert "line 3" in found["plants"]["problem"]
    assert [one["name"] for one in found["plants"]["creatures"]] == ["bob"]
    with pytest.raises(PackageError, match="line 3"):
        install_package_spec(str(author.tree.root))


def test_the_range_of_the_new_version_is_told(author):
    install_package_spec("@plants")
    assert untried_note("plants") == ""
    author.versions.clear()
    author.publish("v2.0.0", framework=">=99")
    update_package("plants")
    note = untried_note("plants")
    assert "v2.0.0" in note and ">=99" in note
    assert untried_note("absent") == ""


def test_an_agent_is_told_whose_file_it_changed(tmp_path):
    packages, own = locations.packages_dir(), tmp_path / "own"
    own.mkdir()
    for name, record in (("market", {"spec": "@market"}), ("copied", {})):
        (packages / name).mkdir(parents=True)
        (packages / name / ".kt_install_info.json").write_text(json.dumps(record))
    locations.write_link("linked", own)
    said = {n: note_on_change(packages / n / "a.md") for n in ("market", "copied")}
    assert all(f"package {name}" in note for name, note in said.items())
    assert [n for n, note in said.items() if "update" in note] == ["market"]
    for path in (own / "a.md", packages / "linked.link", tmp_path / "a.md"):
        assert note_on_change(path) == ""
