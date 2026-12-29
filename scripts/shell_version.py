"""The version in which the desktop app itself changed last, apart from the KT inside it.

Every release builds an app, most of them the same one with another KT in it. The version is
found by comparing the files the app is made of with those of the releases before, newest
first. It goes into the package as ``shell_version.txt``, so that KT asks for a new app only
when there is something new in it (``launcher/newer.py``).

Usage::

    python scripts/shell_version.py find 3.0.1     # needs the history and its tags
    python scripts/shell_version.py write 3.0.0    # before a wheel or a release tree is built
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "src" / "kohakuterrarium" / "shell_version.txt"
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "src")]

import set_pyproject_version as project  # noqa: E402

from kohakuterrarium.launcher.versions import is_newer, version_key  # noqa: E402

# What the app is made of, and what of that no installed app has.
PARTS = (
    "packaging/desktop/src-tauri",
    "packaging/desktop/shell",
    "packaging/desktop/macos/app.entitlements",
    "packaging/desktop/macos/python.entitlements",
    "packaging/desktop/python-runtime.json",
    "packaging/desktop/stage_runtime.py",
    "packaging/icons",
    "src/kohakuterrarium/app_icons",
    "src/kohakuterrarium/launcher",
)
LEFT_OUT = (
    "*.md",
    "packaging/desktop/src-tauri/tests",
    "src/kohakuterrarium/launcher/android.py",
)
NIGHTLY_TAG = "nightly-"


def git(root: Path, *command: str) -> subprocess.CompletedProcess:
    options = {"capture_output": True, "text": True, "encoding": "utf-8"}
    done = subprocess.run(["git", *command], cwd=root, **options)
    if done.returncode not in (0, 1):
        raise SystemExit(f"git {command[0]}: {done.stderr.strip()}")
    return done


def releases(root: Path) -> dict[str, str]:
    """The tag of each release, candidate and nightly, by its version."""
    found = {}
    for tag in git(root, "tag", "--list", "v*", f"{NIGHTLY_TAG}*").stdout.split():
        version = tag.removeprefix("v")
        if tag.startswith(NIGHTLY_TAG):
            text = git(root, "show", f"{tag}:pyproject.toml").stdout
            before = project.VERSION_LINE.search(text)
            if before is None:
                continue
            version = project.nightly(before[1], tag.removeprefix(NIGHTLY_TAG))
        if version_key(version) is not None:
            found[version] = tag
    return found


def is_same_app(root: Path, tag: str) -> bool:
    """Whether the app of ``tag`` is made of the same files as that of this commit."""
    without = [f":(exclude,glob)**/{name}" for name in LEFT_OUT if "/" not in name]
    without += [f":(exclude){name}" for name in LEFT_OUT if "/" in name]
    paths = [*PARTS, *without]
    return git(root, "diff", "--quiet", tag, "HEAD", "--", *paths).returncode == 0


def changed_in(version: str, root: Path = ROOT) -> str:
    """The first version of the run of equal apps that ends with ``version``, this commit."""
    if git(root, "rev-parse", "--is-shallow-repository").stdout.strip() != "false":
        raise SystemExit("the releases before are not in this shallow checkout")
    before = {v: tag for v, tag in releases(root).items() if is_newer(version, v)}
    first = version
    for older in sorted(before, key=version_key, reverse=True):
        if not is_same_app(root, before[older]):
            break
        first = older
    return first


def write(version: str, target: Path = TARGET) -> None:
    if version_key(version) is None:
        raise SystemExit(f"{version!r} is no version of the desktop app")
    target.write_text(f"{version}\n", encoding="utf-8")


def main(argv: list[str]) -> None:
    match argv:
        case ["find", version]:
            print(changed_in(version))
        case ["write", version]:
            write(version)
        case _:
            raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
