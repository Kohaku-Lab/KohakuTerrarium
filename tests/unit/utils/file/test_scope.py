"""Which paths a set of open folders covers."""

import pytest

from kohakuterrarium.utils.file.scope import FolderScope


@pytest.fixture
def tree(tmp_path):
    for name in ("code/deep", "data/mine", "data/other", "lib", "elsewhere"):
        (tmp_path / name).mkdir(parents=True)
    return tmp_path


@pytest.fixture
def scope(tree):
    return FolderScope(
        [tree / "code", tree / "data", tree / "missing"],
        own=[tree / "data" / "mine"],
        readable=[tree / "lib"],
        private=[tree / "data"],
    )


def test_what_each_folder_allows(tree, scope):
    expected = {
        "code": ("", "", "outside"),
        "code/deep/new": ("", "", ""),
        "data": ("private", "private", "private"),
        "data/other": ("private", "private", "private"),
        "data/mine/a": ("", "", ""),
        "lib/a": ("", "private", "private"),
        "elsewhere": ("outside", "outside", "outside"),
        "code/../elsewhere": ("outside", "outside", "outside"),
        "code/../data": ("private", "private", "private"),
    }
    found = {
        name: tuple(
            scope.refusal(tree / name, access) for access in ("read", "write", "whole")
        )
        for name in expected
    }
    assert found == expected
    # A folder that holds private data can be read around, but not moved.
    around = FolderScope([tree], private=[tree / "data"])
    assert around.refusal(tree) == ""
    assert around.refusal(tree, "whole") == "private"


def test_a_named_private_folder_is_left_out(tree, scope):
    assert scope.named == [
        (tree / "code").resolve(),
        (tree / "missing").resolve(),
    ]


def test_relative_paths_start_at_the_base(tree, scope):
    assert scope.refusal("deep", base=tree / "code") == ""
    assert scope.refusal("../elsewhere", base=tree / "code") == "outside"
