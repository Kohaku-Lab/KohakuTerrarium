"""Resolve what ``HEAD`` names without loading the repository's configuration."""

import re
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.utils.gitview.process import Deadline, GitViewError, run_git
from kohakuterrarium.utils.gitview.repo import Repo, read_small

_REF_LIMIT = 8 * 1024
_PACKED_LIMIT = 128 * 1024 * 1024
_TABLE_LIMIT = 256 * 1024 * 1024
_OID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
_REF = re.compile(r"refs/[^\x00-\x20\x7f\\:?*\[~^]+\Z")
_PER_WORKTREE = ("refs/bisect/", "refs/worktree/", "refs/rewritten/")


@dataclass(frozen=True)
class Head:
    """The commit a working tree is on; ``oid`` is None before the first commit."""

    oid: str | None
    branch: str | None


def _branch(ref: str | None) -> str | None:
    return ref.removeprefix("refs/heads/") if ref else None


def _check_ref(name: str) -> str:
    if not _REF.match(name) or ".." in name:
        raise GitViewError("unsupported", "HEAD names an invalid ref")
    return name


def _packed(common_dir: Path, ref: str) -> str | None:
    data = read_small(common_dir / "packed-refs", _PACKED_LIMIT)
    match = data and re.search(
        rb"^([0-9a-f]{40,64}) " + re.escape(ref.encode()) + rb"\r?$", data, re.M
    )
    return match[1].decode() if match else None


def _from_files(repo: Repo) -> Head:
    ref: str | None = None
    path = repo.git_dir / "HEAD"
    for _ in range(5):
        data = read_small(path, _REF_LIMIT)
        text = (data or b"").decode("utf-8", "replace").strip()
        if text.startswith("ref:"):
            ref = _check_ref(text[4:].strip())
            home = repo.git_dir if ref.startswith(_PER_WORKTREE) else repo.common_dir
            path = home / ref
            continue
        oid = text if _OID.match(text) else None
        if oid is None and ref is not None:
            oid = _packed(repo.common_dir, ref)
        return Head(oid, _branch(ref))
    raise GitViewError("unsupported", "HEAD is a loop")


def _table_dir(home: Path, scratch: Path, object_format: str) -> Path:
    """Copy one reftable stack into a Git directory of its own."""
    target = scratch / f"refs-{len(list(scratch.glob('refs-*')))}"
    (target / "refs").mkdir(parents=True)
    (target / "objects").mkdir()
    (target / "reftable").mkdir()
    (target / "HEAD").write_text("ref: refs/heads/.invalid\n", encoding="utf-8")
    (target / "config").write_text(
        "[core]\n\trepositoryformatversion = 1\n\tbare = true\n"
        f"[extensions]\n\trefStorage = reftable\n\tobjectFormat = {object_format}\n",
        encoding="utf-8",
    )
    total = 0
    for item in (home / "reftable").iterdir():
        info = item.lstat()
        total += info.st_size
        if not stat.S_ISREG(info.st_mode) or total > _TABLE_LIMIT:
            raise GitViewError("unsupported", "unreadable reftable")
        shutil.copyfile(item, target / "reftable" / item.name)
    return target


def _from_tables(
    repo: Repo, scratch: Path, env: dict[str, str], deadline: Deadline, fmt: str
) -> Head:
    def ask(git_dir: Path, *args: str) -> str | None:
        settings = {
            k: v
            for k, v in env.items()
            if k not in ("GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY")
        }
        settings["GIT_DIR"] = str(git_dir)
        try:
            out = run_git(
                list(args), cwd=scratch, env=settings, deadline=deadline, limit=4096
            )
        except GitViewError as exc:
            if exc.reason != "failed":
                raise
            return None
        return out.data.decode("utf-8", "replace").strip() or None

    own = _table_dir(repo.git_dir, scratch, fmt)
    ref = ask(own, "symbolic-ref", "-q", "HEAD")
    if ref is None:
        return Head(ask(own, "rev-parse", "--verify", "-q", "HEAD"), None)
    shared = _table_dir(repo.common_dir, scratch, fmt) if repo.is_linked else own
    oid = ask(shared, "rev-parse", "--verify", "-q", _check_ref(ref))
    return Head(oid, _branch(ref))


def resolve_head(
    repo: Repo,
    *,
    scratch: Path,
    env: dict[str, str],
    deadline: Deadline,
    object_format: str,
    reftable: bool,
) -> Head:
    """Return the commit and branch ``HEAD`` stands for."""
    try:
        if reftable:
            return _from_tables(repo, scratch, env, deadline, object_format)
        return _from_files(repo)
    except OSError as exc:
        raise GitViewError("failed", f"HEAD is unreadable: {exc}") from exc


def named_commit(repo: Repo, name: str) -> str | None:
    """The commit of a branch or tag of the repository's files, None for no such name."""
    if ".." in name:
        return None
    for ref in (f"refs/heads/{name}", f"refs/tags/{name}", f"refs/remotes/{name}"):
        if not _REF.match(ref):
            return None
        try:
            data = read_small(repo.common_dir / ref, _REF_LIMIT)
            text = (data or b"").decode("utf-8", "replace").strip()
            if found := text if _OID.match(text) else _packed(repo.common_dir, ref):
                return found
        except OSError as exc:
            raise GitViewError("failed", f"{ref} is unreadable: {exc}") from exc
    return None


def branch_name(repo: Repo) -> str | None:
    """Return the branch a ``HEAD`` file names, for labelling a repository."""
    try:
        return _from_files(repo).branch
    except GitViewError:
        return None
