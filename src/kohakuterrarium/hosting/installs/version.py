import importlib.metadata
import site
import subprocess
from pathlib import Path

import kohakuterrarium
from kohakuterrarium import __version__
from kohakuterrarium.hosting.installs.words import say
from kohakuterrarium.launcher.migration import is_launcher_install
from kohakuterrarium.launcher.package_install import package_install


def detect_install_source() -> str:
    """Best-effort detection of how KohakuTerrarium is installed."""
    if package := package_install():
        if not package.called:
            unnamed = "package {name} of an external package manager"
            return say(unnamed, name=package.package)
        packaged = "{manager} package {name}"
        return say(packaged, manager=package.called, name=package.package)
    # a release tree the launcher installed (one-line installer, desktop app): its pip
    # metadata only says how the tree was built
    if is_launcher_install():
        return say("by its own installer (kt self-update)")
    try:
        dist = importlib.metadata.distribution("KohakuTerrarium")
    except importlib.metadata.PackageNotFoundError:
        return say("from source, not installed")

    direct_url = None
    try:
        direct_url = dist.read_text("direct_url.json")
    except FileNotFoundError:
        direct_url = None

    if direct_url:
        direct_url_lower = direct_url.lower()
        if '"editable": true' in direct_url_lower:
            return say("from source, editable")
        if '"url": "file://' in direct_url_lower:
            return say("from a folder")
        if '"vcs_info"' in direct_url_lower:
            return say("from git")

    package_path = Path(__file__).resolve()
    site_roots = []
    try:
        site_roots.extend(Path(p).resolve() for p in site.getsitepackages())
    except Exception:
        pass
    user_site = site.getusersitepackages()
    if user_site:
        site_roots.append(Path(user_site).resolve())

    if any(root in package_path.parents for root in site_roots):
        return say("with pip or its like")
    return say("from source")


def get_package_version() -> str:
    """Return the best available package version string."""
    try:
        return importlib.metadata.version("KohakuTerrarium")
    except importlib.metadata.PackageNotFoundError:
        return __version__


def _repo_root() -> Path:
    """Return the expected source repository root."""
    return Path(kohakuterrarium.__file__).resolve().parents[2]


def get_git_info() -> dict[str, str | bool]:
    """Return best-effort git identity for a source checkout."""
    repo_root = _repo_root()
    git_dir = repo_root / ".git"
    if not git_dir.exists():
        return {
            "available": False,
            "commit": "",
            "short_commit": "",
            "branch": "",
            "dirty": False,
            "summary": "not available in installed artifact",
        }

    try:
        commit = subprocess.run(
            ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        short_commit = subprocess.run(
            ["git", "-C", str(repo_root), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        branch = subprocess.run(
            ["git", "-C", str(repo_root), "rev-parse", "--abbrev-ref", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        dirty = (
            subprocess.run(
                ["git", "-C", str(repo_root), "status", "--porcelain"],
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
            != ""
        )
        summary = short_commit or commit or "unknown"
        if dirty and summary:
            summary = f"{summary} (dirty)"
        return {
            "available": True,
            "commit": commit or "",
            "short_commit": short_commit or "",
            "branch": branch or "",
            "dirty": dirty,
            "summary": summary or "unknown",
        }
    except Exception:
        return {
            "available": False,
            "commit": "",
            "short_commit": "",
            "branch": "",
            "dirty": False,
            "summary": "unknown",
        }
