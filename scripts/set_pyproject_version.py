"""Read, compute and stamp the version fields in ``pyproject.toml``.

``[project] version`` is the single source of truth; ``__version__`` of the
package is stamped with it. The nightly workflow asks
this script for the version rather than composing one inline, which is how a
build ends up claiming a version unrelated to the tree it was cut from.

Usage::

    python scripts/set_pyproject_version.py read
    python scripts/set_pyproject_version.py nightly     # X.Y.(Z+1).devYYYYmmdd
    python scripts/set_pyproject_version.py write 2.1.2.dev20260905030000
    python scripts/set_pyproject_version.py android 2.1.2.dev20260905   # + version_code
    python scripts/set_pyproject_version.py 2.1.2.dev20260905030000   # legacy form
"""

import re
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = REPO_ROOT / "pyproject.toml"

INIT_PY = Path("src/kohakuterrarium/__init__.py")

VERSION_LINE = re.compile(r'^version = "([^"]*)"', re.MULTILINE)
INIT_LINE = re.compile(r'^__version__ = "[^"]*"', re.MULTILINE)
CORE = re.compile(r"^(\d+)\.(\d+)\.(\d+)")
NIGHTLY = re.compile(r"^(\d+)\.(\d+)\.(\d+)\.dev(\d{8})$")
RELEASE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
VERSION_CODE_LINE = re.compile(r'^version_code = "[^"]*"', re.MULTILINE)
# The last three digits of an Android version code number the nightlies of one release.
NIGHTLY_SLOTS = 999


def read() -> str:
    """Return the current ``[project] version`` string."""
    match = VERSION_LINE.search(PYPROJECT.read_text(encoding="utf-8"))
    if not match:
        raise SystemExit("no ``version = ...`` line matched in pyproject.toml")
    return match.group(1)


def nightly(version: str) -> str:
    """Return a PEP 440 dev release of the NEXT patch: ``X.Y.(Z+1).devYYYYmmdd``.

    Sorts above the released ``X.Y.Z`` and below the ``X.Y.Z+1`` it
    anticipates, so ``pip install --pre`` upgrades onto a nightly and the
    eventual patch release reads as the summary of those nightlies.

    The stamp is the UTC date, matching the ``nightly-YYYYmmdd`` release tag.
    Nightlies are cut once a day, so a finer stamp only lengthens the string.
    No ``+local`` segment: PyPI rejects local versions outright.
    """
    core = CORE.match(version)
    if not core:
        raise SystemExit(f"cannot parse version {version!r}")
    major, minor, patch_num = (int(g) for g in core.groups())
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    return f"{major}.{minor}.{patch_num + 1}.dev{stamp}"


def android_version_code(version: str, released: date | None = None) -> str:
    """Return the Android version code for a release or one of its nightlies.

    ``X.Y.Z`` encodes as ``<major><minor:02><patch:02>000``. A nightly
    ``X.Y.Z.devYYYYmmdd`` takes the code of ``X.Y.(Z-1)`` plus the days since
    ``released``, the day that release was tagged, so it installs over that
    release and under the next one.
    """
    stable = RELEASE.match(version)
    if stable:
        major, minor, patch_num = (int(g) for g in stable.groups())
        return f"{major}{minor:02}{patch_num:02}000"
    dev = NIGHTLY.match(version)
    if not dev:
        raise SystemExit(f"no Android version code for {version!r}")
    major, minor, patch_num = (int(g) for g in dev.groups()[:3])
    if patch_num == 0 or released is None:
        raise SystemExit(f"{version!r} follows no tagged release")
    slot = (datetime.strptime(dev.group(4), "%Y%m%d").date() - released).days + 1
    if not 1 <= slot <= NIGHTLY_SLOTS:
        raise SystemExit(
            f"{version!r} is day {slot} after its release; "
            f"a release has {NIGHTLY_SLOTS} nightly codes"
        )
    return f"{major}{minor:02}{patch_num - 1:02}{slot:03}"


def release_date(version: str) -> date | None:
    """Return the day the release a nightly ``version`` follows was tagged."""
    dev = NIGHTLY.match(version)
    if not dev or int(dev.group(3)) == 0:
        return None
    tag = f"v{dev.group(1)}.{dev.group(2)}.{int(dev.group(3)) - 1}"
    shown = subprocess.run(
        ["git", "log", "-1", "--format=%cd", "--date=format:%Y-%m-%d", tag, "--"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    if shown.returncode != 0 or not shown.stdout.strip():
        raise SystemExit(f"release tag {tag} is not in this checkout")
    return date.fromisoformat(shown.stdout.strip())


def patch_android(version: str) -> str:
    """Stamp ``version`` and its Android version code; return the code."""
    code = android_version_code(version, release_date(version))
    patch(version)
    text = PYPROJECT.read_text(encoding="utf-8")
    updated, count = VERSION_CODE_LINE.subn(f'version_code = "{code}"', text)
    if count != 1:
        raise SystemExit(f"expected 1 version_code line, matched {count}")
    PYPROJECT.write_text(updated, encoding="utf-8")
    print(f"[set_pyproject_version] version_code -> {code}")
    return code


def patch(version: str) -> None:
    """Rewrite the version fields in pyproject.toml and the package's ``__version__``."""
    init = PYPROJECT.parent / INIT_PY
    source, stamped = INIT_LINE.subn(
        f'__version__ = "{version}"', init.read_text(encoding="utf-8")
    )
    if stamped != 1:
        raise SystemExit(f"expected 1 __version__ line, matched {stamped}")
    text = PYPROJECT.read_text(encoding="utf-8")
    # Project packaging and Briefcase each read their own top-level version field.
    updated, count = VERSION_LINE.subn(f'version = "{version}"', text)
    if count == 0:
        raise SystemExit("no ``version = ...`` line matched in pyproject.toml")
    PYPROJECT.write_text(updated, encoding="utf-8")
    init.write_text(source, encoding="utf-8")
    print(f"[set_pyproject_version] patched {count} version line(s) -> {version}")


def main() -> int:
    """Dispatch read / nightly / write / android, accepting the legacy bare-version form."""
    args = sys.argv[1:]
    if not args:
        print(
            "usage: set_pyproject_version.py "
            "{read|nightly|write <version>|android <version>|<version>}",
            file=sys.stderr,
        )
        return 2

    action = args[0]
    if action == "read":
        print(read())
    elif action == "nightly":
        print(nightly(read()))
    elif action == "write":
        if len(args) != 2:
            print("usage: set_pyproject_version.py write <version>", file=sys.stderr)
            return 2
        patch(args[1])
    elif action == "android":
        if len(args) != 2:
            print("usage: set_pyproject_version.py android <version>", file=sys.stderr)
            return 2
        patch_android(args[1])
    elif len(args) == 1:
        patch(action)
    else:
        print(f"unknown action {action!r}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
