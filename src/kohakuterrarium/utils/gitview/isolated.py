"""A temporary Git directory that borrows a repository's objects and nothing else."""

import os
import re
import shutil
import stat
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from kohakuterrarium.utils.gitview.head import Head, resolve_head
from kohakuterrarium.utils.gitview.process import (
    Deadline,
    GitOutput,
    GitViewError,
    run_git,
)
from kohakuterrarium.utils.gitview.repo import (
    Repo,
    check_object_stores,
    read_small,
)

# Files above this size are never opened for a line-by-line comparison.
BIG_FILE = 5 * 1024 * 1024
_CONFIG_LIMIT = 1024 * 1024
_IGNORE_LIMIT = 1024 * 1024
_INDEX_LIMIT = 512 * 1024 * 1024
_EMPTY = {
    "sha1": (
        "4b825dc642cb6eb9a060e54bf8d69288fbee4904",
        "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391",
    ),
    "sha256": (
        "6ef19b41225c5369f1c104d45d8d85efa9b057b53b14b4b9b939dd74decc5321",
        "473a0f4c3be8a93681a267e3b1e9a7dcda1185436fe141f7749120a303721813",
    ),
}
_BOOL = re.compile(r"(?:true|false|yes|no|on|off|1|0)\Z", re.I)
_COPIED = {
    "core.autocrlf": re.compile(r"(?:true|false|input)\Z", re.I),
    "core.eol": re.compile(r"(?:lf|crlf|native)\Z", re.I),
    "core.filemode": _BOOL,
    "core.symlinks": _BOOL,
    "core.ignorecase": _BOOL,
    "core.precomposeunicode": _BOOL,
}
_CONFIG = """\
[core]
	repositoryformatversion = 1
	bare = false
	fsmonitor = false
	untrackedCache = false
	fscache = true
	hooksPath = nowhere
	attributesFile = nowhere
	excludesFile = nowhere
	quotePath = false
	safecrlf = false
	longpaths = true
	bigFileThreshold = {big}
{core}[extensions]
	objectFormat = {fmt}
[diff]
	renames = true
	renameLimit = 400
[submodule]
	recurse = false
[protocol]
	allow = never
"""


class IsolatedGit:
    """Runs Git for one working tree from a Git directory of our own."""

    def __init__(self, repo: Repo, folder: Path, deadline: Deadline) -> None:
        self.repo = repo
        self._folder = folder
        self._deadline = deadline
        self._git_dir = folder / "git"
        self._env = _base_env(folder)
        user, own = self._settings()
        self._format = own.get("extensions.objectformat", "sha1").lower()
        if self._format not in _EMPTY:
            raise GitViewError("unsupported", "unknown object format")
        self.head: Head = resolve_head(
            repo,
            scratch=folder,
            env=self._env,
            deadline=deadline,
            object_format=self._format,
            reftable=own.get("extensions.refstorage", "").lower() == "reftable",
        )
        self._build({**user, **own}, user.get("core.excludesfile"))

    @property
    def base(self) -> str:
        """The tree-ish the working tree is compared with."""
        return self.head.oid or _EMPTY[self._format][0]

    @property
    def empty_blob(self) -> str:
        return _EMPTY[self._format][1]

    def run(self, *args: str, limit: int, stdin: bytes = b"") -> GitOutput:
        """Run one command against the working tree."""
        return run_git(
            list(args),
            cwd=self._folder,
            env=self._env,
            deadline=self._deadline,
            limit=limit,
            stdin=stdin,
        )

    def update_index(self, *args: str, stdin: bytes) -> None:
        """Change the index copy, which keeps its time.

        By that time Git knows which files may have changed without a sign of it.
        """
        index = self._git_dir / "index"
        times = index.stat() if index.exists() else None
        self.run("update-index", *args, limit=65536, stdin=stdin)
        if times is not None:
            os.utime(index, ns=(times.st_atime_ns, times.st_mtime_ns))

    def _settings(self) -> tuple[dict[str, str], dict[str, str]]:
        """Return the user's settings and the repository's, both as plain data."""
        user_env = {
            k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")
        }
        user_env["GIT_DIR"] = str(self._folder / "none")
        user = self._read_config(["--includes"], user_env)
        own: dict[str, str] = {}
        for source in (
            self.repo.common_dir / "config",
            self.repo.git_dir / "config.worktree",
        ):
            data = read_small(source, _CONFIG_LIMIT)
            if data is None:
                continue
            copy = self._folder / "repo-config"
            copy.write_bytes(data)
            own |= self._read_config(["--no-includes", "--file", str(copy)], self._env)
        return user, own

    def _read_config(self, where: list[str], env: dict[str, str]) -> dict[str, str]:
        try:
            out = run_git(
                ["config", *where, "--null", "--list"],
                cwd=self._folder,
                env=env,
                deadline=self._deadline,
                limit=4 * 1024 * 1024,
            )
        except GitViewError as exc:
            if exc.reason != "failed":
                raise
            return {}
        found: dict[str, str] = {}
        for item in out.data.decode("utf-8", "replace").split("\0"):
            key, _, value = item.partition("\n")
            found[key] = value
        return found

    def _build(self, settings: dict[str, str], excludes: str | None) -> None:
        git_dir = self._git_dir
        (git_dir / "refs").mkdir(parents=True)
        (git_dir / "info").mkdir()
        core = "".join(
            f"\t{key.removeprefix('core.')} = {settings[key]}\n"
            for key, allowed in _COPIED.items()
            if key in settings and allowed.match(settings[key])
        )
        (git_dir / "config").write_text(
            _CONFIG.format(big=BIG_FILE, core=core, fmt=self._format),
            encoding="utf-8",
        )
        (git_dir / "HEAD").write_text(
            self.head.oid or "ref: refs/heads/none", encoding="utf-8"
        )
        (git_dir / "info" / "exclude").write_bytes(self._excludes(excludes))
        self._copy_index()
        objects = self.repo.common_dir / "objects"
        check_object_stores(objects)
        self._env |= {
            "GIT_DIR": str(git_dir),
            "GIT_WORK_TREE": str(self.repo.root),
            "GIT_INDEX_FILE": str(git_dir / "index"),
            "GIT_OBJECT_DIRECTORY": str(objects),
        }

    def _excludes(self, users: str | None) -> bytes:
        if users:
            path = Path(users).expanduser()
        else:
            home = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
            path = Path(home) / "git" / "ignore"
        parts = [path, self.repo.common_dir / "info" / "exclude"]
        return b"\n".join(read_small(p, _IGNORE_LIMIT) or b"" for p in parts) + b"\n"

    def _copy_index(self) -> None:
        """Copy the index with its timestamp, which Git compares files against."""
        for source in (
            self.repo.git_dir / "index",
            *self.repo.git_dir.glob("sharedindex.*"),
        ):
            try:
                info = source.lstat()
            except FileNotFoundError:
                continue
            if not stat.S_ISREG(info.st_mode) or info.st_size > _INDEX_LIMIT:
                raise GitViewError("unsupported", "unreadable index")
            shutil.copy2(source, self._git_dir / source.name)


def _base_env(folder: Path) -> dict[str, str]:
    """Return an environment without inherited or user-level Git settings."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    return env | {
        "HOME": str(folder),
        "XDG_CONFIG_HOME": str(folder),
        "LC_ALL": "C",
        "GIT_DIR": str(folder / "none"),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_ATTR_NOSYSTEM": "1",
        "GIT_NO_LAZY_FETCH": "1",
        "GIT_NO_REPLACE_OBJECTS": "1",
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_PAGER": "cat",
        "GIT_TERMINAL_PROMPT": "0",
    }


@contextmanager
def isolated_git(repo: Repo, deadline: Deadline) -> Iterator[IsolatedGit]:
    """Yield a runner for ``repo`` and remove its temporary folder afterwards."""
    with tempfile.TemporaryDirectory(
        prefix="kt-gitview-", ignore_cleanup_errors=True
    ) as name:
        try:
            yield IsolatedGit(repo, Path(name).resolve(), deadline)
        except OSError as exc:
            raise GitViewError("failed", str(exc)) from exc
