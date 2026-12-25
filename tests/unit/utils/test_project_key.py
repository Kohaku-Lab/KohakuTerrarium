"""One key per project, from any folder and worktree of it."""

import re

from kohakuterrarium.utils.project_key import project_key
from tests.helpers.packages.git_tree import Tree


def test_subfolders_and_worktrees_share_the_key_of_the_main_checkout(tmp_path):
    tree = Tree(tmp_path / "My Project")
    tree.commit(**{"src/a.txt": "1\n"})
    linked = tmp_path / "elsewhere"
    tree.git("worktree", "add", "-q", "-b", "side", str(linked))

    key = project_key(tree.root)

    assert re.fullmatch(r"My-Project-[0-9a-f]{10}", key)
    assert project_key(tree.root / "src") == key
    assert project_key(str(linked)) == key
    assert project_key(linked / "src") == key


def test_same_named_projects_and_plain_folders_stay_apart(tmp_path):
    plain = tmp_path / "one" / "app"
    other = tmp_path / "two" / "app"
    (plain / "src").mkdir(parents=True)
    other.mkdir(parents=True)

    keys = {project_key(folder) for folder in (plain, plain / "src", other)}

    assert len(keys) == 3
    assert project_key(plain / ".." / "app") == project_key(plain)


def test_a_worktree_of_a_bare_repository_is_named_after_the_repository(tmp_path):
    tree = Tree(tmp_path / "origin")
    tree.commit(a="1\n")
    tree.git("clone", "-q", "--bare", str(tree.root), str(tmp_path / "store.git"))
    for name in ("first", "second"):
        tree.git(
            f"--git-dir={tmp_path / 'store.git'}",
            "worktree",
            "add",
            "-q",
            "-b",
            name,
            str(tmp_path / name),
        )

    key = project_key(tmp_path / "first")

    assert key.startswith("store.git-")
    assert project_key(tmp_path / "second") == key


def test_a_broken_repository_and_a_missing_folder_still_have_a_key(tmp_path):
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / ".git").write_text("nonsense", encoding="utf-8")

    assert project_key(broken).startswith("broken-")
    assert project_key(tmp_path / "gone").startswith("gone-")
    assert re.fullmatch(r"[\w.-]+", project_key(tmp_path / "名前 (1)"))
