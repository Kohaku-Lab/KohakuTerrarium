"""What a run of tests left in the repository it runs in (``helpers/system/checkout.py``)."""

from tests.helpers.packages.git_tree import Tree
from tests.helpers.system.checkout import Guard


def test_a_run_answers_for_its_own_worktrees_and_in_ci_for_every_branch(tmp_path):
    tree = Tree(tmp_path / "project")
    tree.commit()
    tree.git("branch", "packed")
    tree.git("pack-refs", "--all")
    for name in ("before/one", "during/two", "elsewhere/three"):
        folder, _, branch = name.partition("/")
        if folder == "during":
            guard = Guard(tree.root / ".git")
        tree.git("worktree", "add", "-q", "-b", f"kt/{branch}", str(tmp_path / name))
    [mine] = guard.left_by(tmp_path / "during", every_branch=False)
    assert mine.startswith("worktree two: ")
    left = guard.left_by(tmp_path / "during", every_branch=True)
    assert left == [mine, "branch kt/three", "branch kt/two"]
