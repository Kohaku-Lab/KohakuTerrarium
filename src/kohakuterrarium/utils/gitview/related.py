"""Other repositories a creature may be working in: worktrees, submodules, nested ones."""

from pathlib import Path

from kohakuterrarium.utils.gitview.head import branch_name
from kohakuterrarium.utils.gitview.process import GitViewError
from kohakuterrarium.utils.gitview.repo import Repo, read_small, repo_at

_MAX = 100
_SCAN = 500
_MODULES_LIMIT = 1024 * 1024


def _described(repo: Repo, kind: str) -> dict[str, str | None]:
    return {"root": str(repo.root), "kind": kind, "branch": branch_name(repo)}


def _safe_repo_at(folder: Path) -> Repo | None:
    try:
        return repo_at(folder)
    except (GitViewError, OSError, ValueError):
        return None


def _worktree(admin: Path, common_dir: Path) -> Repo | None:
    """Return a registered worktree that points back to the same repository."""
    data = read_small(admin / "gitdir", 8 * 1024)
    if data is None:
        return None
    folder = Path(data.decode("utf-8", "surrogateescape").strip()).parent
    if not folder.is_absolute():
        folder = admin / folder
    # Both ends must name each other, so a repository cannot claim a stranger's folder.
    if str(folder).startswith(("\\\\", "//")) and folder.drive != admin.drive:
        return None
    repo = _safe_repo_at(folder)
    if repo is None or not repo.is_linked:
        return None
    same = repo.git_dir.resolve() == admin.resolve()
    return repo if same and repo.common_dir.resolve() == common_dir.resolve() else None


def worktrees(repo: Repo) -> list[Repo]:
    """Return the other working trees that share ``repo``'s history."""
    found: list[Repo] = []
    main = _safe_repo_at(repo.common_dir.parent)
    if repo.is_linked and main is not None and main.git_dir == repo.common_dir:
        found.append(main)
    try:
        admins = sorted((repo.common_dir / "worktrees").iterdir())[:_MAX]
    except OSError:
        return found
    linked = (_worktree(admin, repo.common_dir) for admin in admins)
    return found + [w for w in linked if w and w.git_dir != repo.git_dir]


def _submodule_paths(root: Path) -> list[str]:
    data = read_small(root / ".gitmodules", _MODULES_LIMIT) or b""
    paths = []
    for line in data.decode("utf-8", "replace").splitlines():
        key, equals, value = line.partition("=")
        if equals and key.strip().lower() == "path":
            paths.append(value.strip().strip('"'))
    return paths


def _inside(root: Path, names: list[str]) -> list[Repo]:
    found = []
    for name in names[:_MAX]:
        if not name or "\0" in name or Path(name).is_absolute() or Path(name).drive:
            continue
        folder = root / name
        links = (p.is_symlink() for p in (folder, *folder.parents) if p != root)
        if ".." in folder.parts or any(links):
            continue
        nested = _safe_repo_at(folder)
        if nested is not None:
            found.append(nested)
    return found


def related_repos(repo: Repo, nested: list[str]) -> list[dict[str, str | None]]:
    """Describe ``repo`` and every repository reachable from it.

    ``nested`` holds the untracked folders that are repositories of their own.
    """
    submodules = _inside(repo.root, _submodule_paths(repo.root))
    known = {r.root for r in submodules}
    others = [r for r in _inside(repo.root, nested) if r.root not in known]
    return [
        _described(repo, "worktree" if repo.is_linked else "main"),
        *(
            _described(w, "worktree" if w.is_linked else "main")
            for w in worktrees(repo)
        ),
        *(_described(r, "submodule") for r in submodules),
        *(_described(r, "nested") for r in others),
    ]


def repos_below(folder: Path) -> list[dict[str, str | None]]:
    """Describe the repositories directly inside a folder that is not one itself."""
    try:
        names = sorted(p.name for p in folder.iterdir())[:_SCAN]
    except OSError:
        return []
    return [_described(r, "nested") for r in _inside(folder, names)]
