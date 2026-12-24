"""A real Git working tree for tests, made with the real Git program."""

import os
import shutil
import subprocess
from pathlib import Path

# A commit starts no upkeep that goes on beside the test.
_SETTINGS = """[user]
\temail = t@example.com
\tname = t
[core]
\tautocrlf = false
[commit]
\tgpgsign = false
[maintenance]
\tauto = false
[gc]
\tauto = 0
"""


class Tree:
    """A working tree with one commit, and shortcuts to change it."""

    def __init__(self, root: Path, *init: str) -> None:
        self.root = root
        root.mkdir(parents=True, exist_ok=True)
        self.git("init", "-q", "-b", "main", "--template=", *init, ".")
        with open(root / ".git/config", "a", encoding="utf-8") as config:
            config.write(_SETTINGS)

    def copy(self, root: Path) -> "Tree":
        """The same tree, its repository included, in another folder."""
        shutil.copytree(self.root, root)
        copied = object.__new__(Tree)
        copied.root = root
        return copied

    def git(self, *args: str, check: bool = True) -> str:
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env |= {"GIT_CONFIG_NOSYSTEM": "1", "GIT_ALLOW_PROTOCOL": "file:ssh"}
        done = subprocess.run(
            ["git", *args], cwd=self.root, env=env, capture_output=True, timeout=60
        )
        if check and done.returncode:
            raise AssertionError(done.stderr.decode("utf-8", "replace"))
        return done.stdout.decode("utf-8", "replace").strip()

    def write(self, name: str, data: str | bytes) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data.encode() if isinstance(data, str) else data)
        return path

    def commit(self, **files: str | bytes) -> None:
        for name, data in files.items():
            self.write(name, data)
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "c")
