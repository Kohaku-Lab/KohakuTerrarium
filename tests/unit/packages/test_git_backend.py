"""Clones and pulls with the ``git`` program and, where there is none, without it."""

import shutil
import sys

import pytest
from dulwich import porcelain
from dulwich.repo import Repo

from kohakuterrarium.packages import git_backend
from tests.unit.packages.repository import AUTHOR, Origin, version_at


@pytest.fixture(params=["program", "library"])
def backend(request, monkeypatch, tmp_path):
    """With a name of the default branch that is not the one of the repository."""
    config = tmp_path / "gitconfig"
    config.write_text("[init]\n\tdefaultBranch = topic\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    if request.param == "library":
        monkeypatch.setattr(git_backend.shutil, "which", lambda _: None)
    elif shutil.which("git") is None:
        pytest.skip("needs git")
    git_backend._reset_backend_cache_for_tests()
    yield request.param
    git_backend._reset_backend_cache_for_tests()


def test_a_clone_is_at_what_was_asked_for(backend, tmp_path):
    origin = Origin(tmp_path)
    first = origin.publish("1.0", tag=True)
    second = origin.publish("2.0")
    origin.branch("feature", first)
    wanted = {None: "2.0", "v1.0": "1.0", "feature": "1.0", first: "1.0"}
    for number, (ref, version) in enumerate(wanted.items()):
        target = tmp_path / f"clone{number}"
        git_backend.clone_repo(str(origin.bare), target, ref=ref)
        assert version_at(target) == version, ref
        if ref != "v1.0":
            commit = second if ref is None else first
            assert git_backend.head_commit(target) == commit
        # no handle is left open: an install moves the folder next
        target.rename(tmp_path / f"moved{number}")
    assert git_backend.head_commit(tmp_path) == ""


@pytest.mark.parametrize("ref", [None, "no-such-ref"])
def test_a_failed_clone_leaves_no_folder(backend, tmp_path, ref):
    origin = Origin(tmp_path)
    origin.publish("1.0")
    url = str(origin.bare if ref else tmp_path / "gone.git")
    with pytest.raises(RuntimeError, match="Git (clone|checkout)"):
        git_backend.clone_repo(url, tmp_path / "clone", ref=ref)
    assert not (tmp_path / "clone").exists()


def test_a_pull_only_goes_forward(backend, tmp_path):
    origin = Origin(tmp_path)
    origin.publish("1.0", tag=True)
    clone, pinned = tmp_path / "clone", tmp_path / "pinned"
    git_backend.clone_repo(str(origin.bare), clone)
    git_backend.clone_repo(str(origin.bare), pinned, ref="v1.0")
    assert git_backend.is_detached(pinned) and not git_backend.is_detached(clone)
    (clone / "unknown.txt").write_text("a file git does not know")
    assert not git_backend.is_dirty(clone)
    origin.publish("2.0")
    git_backend.pull_repo(clone)
    assert version_at(clone) == "2.0"

    (clone / "kohaku.yaml").write_text("name: walker\nversion: mine\n")
    assert git_backend.is_dirty(clone)
    porcelain.add(str(clone), [str(clone / "kohaku.yaml")])
    porcelain.commit(str(clone), message=b"mine", author=AUTHOR, committer=AUTHOR)
    origin.publish("3.0")
    with pytest.raises(RuntimeError, match="Git pull failed"):
        git_backend.pull_repo(clone)
    with pytest.raises(RuntimeError):
        git_backend.pull_repo(tmp_path)


def test_what_the_repository_has_beyond_a_clone(backend, tmp_path):
    """The newest commit is asked for without a fetch, and told from one that is here."""
    origin = Origin(tmp_path)
    first, newest = origin.publish("1.0", tag=True), origin.publish("2.0")
    origin.branch("feature", first)
    clone = tmp_path / "clone"
    git_backend.clone_repo(str(origin.bare), clone)
    assert git_backend.upstream_commit(clone) == newest
    assert git_backend.contains(clone, newest)

    with Repo(str(clone)) as repo:
        repo.refs[b"refs/heads/master"] = first.encode()
    assert git_backend.upstream_commit(clone) == newest
    assert not git_backend.contains(clone, newest)

    shutil.rmtree(origin.bare)
    assert git_backend.upstream_commit(clone) == ""


def test_without_any_git_it_says_what_to_install(monkeypatch, tmp_path):
    monkeypatch.setattr(git_backend, "_has_native_git", lambda: False)
    monkeypatch.setitem(sys.modules, "dulwich", None)
    with pytest.raises(RuntimeError, match="No git available"):
        git_backend.clone_repo("https://example.com/x.git", tmp_path / "x")
