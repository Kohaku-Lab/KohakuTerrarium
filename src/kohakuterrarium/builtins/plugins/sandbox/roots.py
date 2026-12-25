"""Where a sandboxed command may write, shared by every kernel backend.

The plugin's file-tool checks and each OS confinement backend read the same
roots, so a ``write`` tool call and a shell command agree on what is allowed.
"""

import contextlib
import os
import shutil
import tempfile
from itertools import chain
from pathlib import Path

from kohakuterrarium.modules.sandbox.profile import SandboxProfile

CACHE_ROOTS: tuple[str, ...] = (
    "~/.cache",
    "~/Library/Caches",
    "~/Library/pnpm/store",
    "~/.npm",
)

# Where programs that fetch what they run (``uvx``, ``npx``) put it, by program: the
# variable that names another folder, and the usual one.
RUNNER_CACHES: dict[str, tuple[tuple[str, str], ...]] = {
    "uv": (
        ("UV_CACHE_DIR", "~/.cache/uv"),
        ("UV_PYTHON_INSTALL_DIR", "~/.local/share/uv/python"),
    ),
    "npm": (("npm_config_cache", "~/.npm"),),
    "pip": (("PIP_CACHE_DIR", "~/.cache/pip"),),
    "pnpm": (("", "~/.cache/pnpm"), ("", "~/.local/share/pnpm/store")),
    "yarn": (("YARN_CACHE_FOLDER", "~/.cache/yarn"),),
    "bun": (("BUN_INSTALL_CACHE_DIR", "~/.bun/install/cache"),),
    "deno": (("DENO_DIR", "~/.cache/deno"),),
}

ALWAYS_WRITABLE: tuple[str, ...] = ("/dev",)


def temp_roots() -> list[str]:
    """Shared and per-user temporary directories a command may write."""
    roots = ["/tmp", tempfile.gettempdir()]
    tmpdir = os.environ.get("TMPDIR")
    if tmpdir:
        roots.append(tmpdir)
    return roots


def runner_caches() -> dict[str, list[str]]:
    """The folders of :data:`RUNNER_CACHES` as they are set for this process."""
    return {
        program: [os.environ.get(name) or usual for name, usual in folders]
        for program, folders in RUNNER_CACHES.items()
    }


def uv_tools() -> str:
    """Where uv installs tools for the user. ``uvx`` writes only its ``.lock``."""
    return os.environ.get("UV_TOOL_DIR") or "~/.local/share/uv/tools"


def make_runner_caches(profile: SandboxProfile, workspace: Path) -> None:
    """Make what is missing for the package runners that are here.

    A confined command could not: Landlock grants only what exists, and nothing new
    in a folder above a denied path.
    """
    if profile.fs_write == "deny":
        return
    denied = {expand(one, workspace) for one in denied_paths(profile)}

    def missing(path: Path, program: str) -> bool:
        held = not denied.isdisjoint((path, *path.parents))
        return not (path.exists() or held) and shutil.which(program) is not None

    with contextlib.suppress(OSError):
        for program, folders in runner_caches().items():
            for folder in (expand(one, workspace) for one in folders):
                if missing(folder, program):
                    folder.mkdir(parents=True, exist_ok=True)
        tools = expand(uv_tools(), workspace)
        for name, text in ((".gitignore", "*"), (".lock", "")):
            if missing(tools / name, "uv"):
                tools.mkdir(parents=True, exist_ok=True)
                (tools / name).write_text(text, encoding="utf-8")


def workspace_roots(workspace: Path | str) -> list[str]:
    """Roots writable under ``fs_write=workspace``: cwd, temp roots, caches."""
    caches = dict.fromkeys((*CACHE_ROOTS, *chain(*runner_caches().values())))
    return [str(workspace), *temp_roots(), *caches, f"{uv_tools()}/.lock"]


def write_roots(profile: SandboxProfile, workspace: Path) -> list[str]:
    """Roots a command may write before ``fs_deny`` is carved out of them."""
    match profile.fs_write:
        case "broad":
            return ["/"]
        case "workspace":
            return [*ALWAYS_WRITABLE, *workspace_roots(workspace)]
        case _:
            return list(ALWAYS_WRITABLE)


def denied_paths(profile: SandboxProfile) -> list[str]:
    """``fs_deny`` entries that name real paths (``%``-prefixed ones are tags)."""
    return [p for p in profile.fs_deny if not p.startswith("%")]


def expand(path: str, cwd: Path) -> Path:
    """``path`` with variables and ``~`` expanded, made absolute against ``cwd``."""
    expanded = Path(os.path.expandvars(path)).expanduser()
    return expanded if expanded.is_absolute() else cwd / expanded
