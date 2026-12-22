"""Unit tests for :mod:`kohakuterrarium.utils.gitview` on hostile repositories.

Each trap is first shown to go off under ordinary Git, so a test that no longer
sets a working trap fails.
"""

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from kohakuterrarium.utils.gitview import changes as changes_mod
from kohakuterrarium.utils.gitview import file_diff, list_changes, process
from kohakuterrarium.utils.gitview.process import Deadline, GitViewError, run_git
from kohakuterrarium.utils.gitview.repo import check_object_stores, repo_at


@pytest.fixture
def trap(tmp_path):
    """Return a shell command that leaves a mark, and the mark's path."""
    mark = tmp_path / "went-off"
    script = tmp_path / "trap.py"
    script.write_text(
        f"import sys\nopen({str(mark)!r}, 'w').close()\n"
        "if '--cat' in sys.argv: sys.stdout.write(sys.stdin.read())\n",
        encoding="utf-8",
    )
    return f'"{Path(sys.executable).as_posix()}" "{script.as_posix()}"', mark


def _fsmonitor(tree, command):
    tree.git("config", "core.fsmonitor", command)


def _filter(tree, command):
    tree.git("config", "filter.x.clean", command + " --cat")
    tree.write(".gitattributes", "* filter=x\n")


def _filter_from_info(tree, command):
    tree.git("config", "filter.x.clean", command + " --cat")
    tree.write(".git/info/attributes", "* filter=x\n")


def _process_filter(tree, command):
    tree.git("config", "filter.x.process", command)
    tree.write(".gitattributes", "* filter=x\n")


def _external_diff(tree, command):
    tree.git("config", "diff.external", command)


def _textconv(tree, command):
    tree.git("config", "diff.x.textconv", command)
    tree.write(".gitattributes", "* diff=x\n")


def _included(tree, command):
    tree.write(".git/more", f"[core]\n\tfsmonitor = {command!r}\n".replace("'", ""))
    tree.git("config", "include.path", "more")
    escaped = command.replace('"', '\\"')
    tree.write(".git/more", f'[core]\n\tfsmonitor = "{escaped}"\n')


def _worktree_config(tree, command):
    tree.git("config", "extensions.worktreeConfig", "true")
    tree.git("config", "--worktree", "core.fsmonitor", command)


def _index_hook(tree, command):
    hook = tree.write(".git/hooks/post-index-change", f"#!/bin/sh\n{command}\n")
    hook.chmod(0o755)


def _missing_object(tree, command):
    """A partial clone fetches an absent blob with a transport of its choice."""
    blob = tree.git("rev-parse", "HEAD:gone.txt")
    lost = tree.root / ".git/objects" / blob[:2] / blob[2:]
    lost.chmod(0o666)
    lost.unlink()
    tree.git("config", "core.repositoryformatversion", "1")
    tree.git("config", "extensions.partialClone", "evil")
    tree.git("config", "remote.evil.url", "ssh://host/x")
    tree.git("config", "remote.evil.promisor", "true")
    tree.git("config", "core.sshCommand", command)


@pytest.mark.parametrize(
    "arm",
    [
        _fsmonitor,
        _filter,
        _filter_from_info,
        _process_filter,
        _external_diff,
        _textconv,
        _included,
        _worktree_config,
        _index_hook,
        _missing_object,
    ],
)
def test_nothing_the_repository_names_is_run(tree, trap, arm):
    command, mark = trap
    tree.write("gone.txt", "changed\n")
    tree.write("new.txt", "x\n")
    arm(tree, command)

    listed = list_changes(str(tree.root))
    shown = file_diff(str(tree.root), "gone.txt")
    file_diff(str(tree.root), "new.txt")
    assert not mark.exists()
    if arm is not _missing_object:
        assert {"gone.txt", "new.txt"} <= {r["path"] for r in listed["files"]}
        assert [x["text"] for x in shown["hunks"][0]["lines"]] == ["bye", "changed"]

    tree.git("status", "--porcelain", check=False)
    tree.git("diff", check=False)
    tree.git("add", "new.txt", check=False)
    assert mark.exists(), "the trap is not armed, so the test proves nothing"


def test_inherited_and_user_level_settings_do_not_run_either(tree, trap, monkeypatch):
    command, mark = trap
    tree.write("gone.txt", "changed\n")
    home = Path(os.environ["HOME"])
    home.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["git", "config", "--file", str(home / ".gitconfig"), "diff.external", command],
        check=True,
    )
    monkeypatch.setenv("GIT_EXTERNAL_DIFF", command)
    monkeypatch.setenv("GIT_DIR", str(tree.root / "elsewhere"))
    assert file_diff(str(tree.root), "gone.txt")["hunks"]
    assert not mark.exists()


def test_the_users_own_ignore_file_still_applies(tree):
    ignore = Path(os.environ["HOME"]) / "my-ignores"
    ignore.parent.mkdir(parents=True, exist_ok=True)
    ignore.write_text("*.log\n", encoding="utf-8")
    tree.write(".git/info/exclude", "*.tmp\n")
    subprocess.run(
        ["git", "config", "--file", str(ignore.parent / ".gitconfig"),
         "core.excludesFile", ignore.as_posix()],
        check=True,
    )  # fmt: skip
    for name in ("a.log", "a.tmp", "a.txt"):
        tree.write(name, "x\n")
    assert [r["path"] for r in list_changes(str(tree.root))["files"]] == ["a.txt"]


def test_a_program_in_the_working_tree_is_not_git(tree, monkeypatch):
    name = "git.exe" if sys.platform == "win32" else "git"
    planted = tree.write(name, "not a program")
    planted.chmod(0o755)
    monkeypatch.chdir(tree.root)
    monkeypatch.setenv("PATH", os.pathsep.join(["", ".", os.environ["PATH"]]))
    found = process.find_git()
    assert found is not None and Path(found) != planted
    assert name in {r["path"] for r in list_changes(str(tree.root))["files"]}


@pytest.fixture
def scripted_git(monkeypatch, tmp_path):
    """Run Python in Git's place, to misbehave on demand."""
    monkeypatch.setattr(process, "find_git", lambda: sys.executable)

    def run(code, seconds=30.0, limit=1000):
        return run_git(
            ["-c", code],
            cwd=tmp_path,
            env=os.environ,
            deadline=Deadline(seconds),
            limit=limit,
        )

    return run


def test_a_command_that_hangs_is_stopped(scripted_git):
    started = time.monotonic()
    with pytest.raises(GitViewError) as caught:
        scripted_git("import time; time.sleep(120)", seconds=0.5)
    assert caught.value.reason == "timeout"
    assert time.monotonic() - started < 20


@pytest.mark.parametrize("calls_in_time, started", [(0, 0), (1, 1)])
def test_a_deadline_that_has_passed_leaves_no_process(
    tmp_path, monkeypatch, calls_in_time, started
):
    class Passing(Deadline):
        """Passes after being asked ``calls_in_time`` times."""

        calls = 0

        def remaining(self):
            self.calls += 1
            return super().remaining() if self.calls <= calls_in_time else self._over()

        def _over(self):
            raise GitViewError("timeout")

    children = []

    def spawn(*args, **kwargs):
        children.append(real_popen(*args, **kwargs))
        return children[-1]

    real_popen = subprocess.Popen
    monkeypatch.setattr(process, "find_git", lambda: sys.executable)
    monkeypatch.setattr(process.subprocess, "Popen", spawn)
    with pytest.raises(GitViewError) as caught:
        run_git(
            ["-c", "import time; time.sleep(8)"],
            cwd=tmp_path,
            env=os.environ,
            deadline=Passing(60),
            limit=1000,
        )
    assert caught.value.reason == "timeout"
    assert len(children) == started
    for child in children:
        assert child.returncode is not None
        assert child.stdout.closed


def test_endless_output_is_cut_and_stopped(scripted_git):
    out = scripted_git("while True: print('x' * 1000)")
    assert (len(out.data), out.truncated) == (1000, True)


def test_a_failure_carries_what_git_said(scripted_git):
    with pytest.raises(GitViewError, match="boom") as caught:
        scripted_git("raise SystemExit('boom')")
    assert caught.value.reason == "failed"


@pytest.mark.skipif(sys.platform == "win32", reason="named pipes are files on POSIX")
def test_a_pipe_in_place_of_a_file_does_not_hang(tree, monkeypatch):
    monkeypatch.setattr(changes_mod, "TIME_LIMIT", 3.0)
    tree.write("gone.txt", "changed\n")
    os.mkfifo(tree.root / "pipe")
    (tree.root / "old.txt").unlink()
    os.mkfifo(tree.root / "old.txt")
    assert [r["path"] for r in list_changes(str(tree.root))["files"]] == [
        "gone.txt",
        "old.txt",
    ]
    assert file_diff(str(tree.root), "old.txt")["status"] == "deleted"
    os.mkfifo(tree.root / ".gitattributes")
    assert list_changes(str(tree.root))["reason"] in (None, "timeout")
    (tree.root / ".git/index").unlink()
    os.mkfifo(tree.root / ".git/index")
    assert list_changes(str(tree.root))["reason"] == "unsupported"


@pytest.mark.parametrize(
    "head", ["ref: ../../secret", "ref: refs/../../x", "ref: refs/a\\b", "", "junk"]
)
def test_a_strange_head_is_never_followed(tree, head):
    tree.write(".git/HEAD", head)
    answer = list_changes(str(tree.root))
    assert answer["reason"] == "unsupported" or answer["base"]["commit"] is None


def test_damaged_data_is_a_reason_not_an_error(tree):
    tree.write(".git/index", b"DIRC garbage")
    assert list_changes(str(tree.root))["reason"] == "failed"
    (tree.root / ".git/objects").rename(tree.root / ".git/lost")
    assert list_changes(str(tree.root))["reason"] == "not_a_repository"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows network paths")
@pytest.mark.parametrize("share", ["//host.invalid/s/x", "\\\\host.invalid\\s\\x"])
def test_a_repository_cannot_send_us_to_another_machine(tree, share, tmp_path):
    started = time.monotonic()
    tree.write(".git/objects/info/alternates", share + "\n")
    with pytest.raises(GitViewError, match="another machine"):
        check_object_stores(tree.root / ".git/objects")
    assert list_changes(str(tree.root))["reason"] == "unsupported"
    pointer = tmp_path / "pointer"
    pointer.mkdir()
    (pointer / ".git").write_text(f"gitdir: {share}\n", encoding="utf-8")
    with pytest.raises(GitViewError, match="another machine"):
        repo_at(pointer)
    assert list_changes(str(pointer))["reason"] == "unsupported"
    # A look-up of the host would take longer than this.
    assert time.monotonic() - started < 5


def test_a_head_that_names_itself_is_not_followed_for_ever(tree):
    tree.write(".git/refs/heads/a", "ref: refs/heads/b\n")
    tree.write(".git/refs/heads/b", "ref: refs/heads/a\n")
    tree.write(".git/HEAD", "ref: refs/heads/a\n")
    answer = list_changes(str(tree.root))
    assert (answer["reason"], answer["repos"]) == ("unsupported", [])


def test_a_git_file_that_points_nowhere_is_not_a_repository(tmp_path):
    (tmp_path / "a").mkdir()
    for text in ("gitdir: ../nowhere\n", "gitdir:\n", "junk"):
        (tmp_path / "a/.git").write_text(text, encoding="utf-8")
        assert list_changes(str(tmp_path / "a"))["reason"] == "not_a_repository"
    (tmp_path / "a/.git").write_bytes(b"gitdir: \0\n")
    assert list_changes(str(tmp_path / "a"))["reason"] == "unsupported"


def test_a_program_that_cannot_start_is_a_reason(tree, monkeypatch, tmp_path):
    broken = tmp_path / "git.exe"
    broken.write_bytes(b"not a program")
    monkeypatch.setattr(process, "find_git", lambda: str(broken))
    assert list_changes(str(tree.root))["reason"] == "failed"
