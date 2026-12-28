"""tree_ops: the pointer to the active release and the release trees on disk."""

import json
import os
import sys

import pytest

from kohakuterrarium.launcher import paths, tree_ops
from kohakuterrarium.launcher.tree_ops import TreeOpError

pytestmark = pytest.mark.usefixtures("cfg_home")


def _install(*versions: str) -> None:
    """Release trees without a date in their manifest, each newer than the one before."""
    for age, version in enumerate(versions):
        root = paths.version_dir(version)
        (root / "site-packages").mkdir(parents=True)
        (root / "manifest.json").write_text(json.dumps({"version": version}))
        os.utime(root, (1_000_000 + age, 1_000_000 + age))


def _on_disk() -> set[str]:
    return {entry.name for entry in paths.versions_dir().iterdir()}


@pytest.mark.parametrize("content", [None, "{not json", "[]", "{}", '{"version": 3}'])
def test_an_unreadable_pointer_counts_as_none(content):
    if content is not None:
        path = paths.active_pointer_path()
        path.parent.mkdir(parents=True)
        path.write_text(content, encoding="utf-8")
    assert tree_ops.read_active_pointer() is None


def test_promoting_replaces_an_earlier_tree_of_the_same_version():
    _install("1.5.1")
    partial = tree_ops.partial_dir_for("1.5.1")
    partial.mkdir()
    (partial / "new").touch()

    final = tree_ops.promote_partial("1.5.1")

    assert final == paths.version_dir("1.5.1")
    assert _on_disk() == {"1.5.1"}
    assert [entry.name for entry in final.iterdir()] == ["new"]
    with pytest.raises(TreeOpError):
        tree_ops.promote_partial("1.5.1")
    assert final.is_dir()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows keeps what is in use")
def test_a_release_in_use_is_not_taken_apart_for_its_successor(monkeypatch):
    monkeypatch.setattr(tree_ops, "HELD_SECONDS", 0)
    _install("1.5.1")
    final = paths.version_dir("1.5.1")
    for name in ("a", "used", "z"):
        (final / name).touch()
    tree_ops.partial_dir_for("1.5.1").mkdir()
    before = sorted(entry.name for entry in final.iterdir())
    with open(final / "used", encoding="utf-8"), pytest.raises(TreeOpError):
        tree_ops.promote_partial("1.5.1")
    assert sorted(entry.name for entry in final.iterdir()) == before


def test_a_sweep_removes_only_half_unpacked_trees():
    _install("1.5.0", "x.partial", "y.partial")
    assert "x.partial" not in [p.version for p in tree_ops.list_installed_versions()]
    assert set(tree_ops.sweep_stale_partials()) == {"x.partial", "y.partial"}
    assert _on_disk() == {"1.5.0"}


def test_a_revert_takes_the_newest_other_release():
    _install("1.4.0", "1.5.0", "1.5.1")
    tree_ops.write_active_pointer("1.5.1", build_id="b2")
    assert tree_ops.revert_active_pointer().version == "1.5.0"
    assert tree_ops.read_active_pointer().version == "1.5.0"


def test_a_revert_without_another_release_changes_nothing():
    _install("1.5.0")
    tree_ops.write_active_pointer("1.5.0")
    with pytest.raises(TreeOpError):
        tree_ops.revert_active_pointer()
    assert tree_ops.read_active_pointer().version == "1.5.0"


@pytest.mark.parametrize(
    ("folder", "init", "version"),
    [
        ("site-packages/kohakuterrarium", '__version__ = "1.2.3"\n', "1.2.3"),
        ("site-packages/kohakuterrarium", "# no version\n", "<no-version>"),
        ("site-packages/kohakuterrarium", None, None),
        ("site-packages", None, None),
        ("", None, None),
    ],
    ids=["whole", "no-version", "empty-package", "no-package", "no-site-packages"],
)
def test_a_release_tree_needs_the_framework_in_it(tmp_path, folder, init, version):
    root = tmp_path / "tree"
    (root / folder).mkdir(parents=True)
    if init is not None:
        (root / folder / "__init__.py").write_text(init, encoding="utf-8")
    if version is None:
        with pytest.raises(TreeOpError):
            tree_ops.smoke_test_tree(root)
    else:
        assert tree_ops.smoke_test_tree(root) == version


def test_a_compiled_release_starts_without_compiling(tmp_path):
    package = tmp_path / "v1" / "site-packages" / "kohakuterrarium" / "core"
    package.mkdir(parents=True)
    (package / "agent.py").write_text("NAME = 1\n", encoding="utf-8")
    tree_ops.compile_release(tmp_path / "v1")
    assert list(package.glob("__pycache__/agent.*.pyc"))
