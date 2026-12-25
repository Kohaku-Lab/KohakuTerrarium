"""A real repository to look at."""

import pytest

from kohakuterrarium.utils.gitview import process
from tests.helpers.packages.git_tree import Tree


@pytest.fixture
def make_tree(tmp_path):
    if process.find_git() is None:
        pytest.skip("needs the git program")
    return lambda name="repo", *init: Tree(tmp_path / name, *init)


@pytest.fixture(scope="session")
def committed(tmp_path_factory):
    if process.find_git() is None:
        pytest.skip("needs the git program")
    repo = Tree(tmp_path_factory.mktemp("committed") / "repo")
    repo.write("dir/keep.txt", "one\ntwo\nthree\n")
    repo.write("old.txt", "".join(f"line {i}\n" for i in range(30)))
    repo.write("gone.txt", "bye\n")
    repo.commit()
    return repo


@pytest.fixture
def tree(committed, tmp_path):
    return committed.copy(tmp_path / "repo")
