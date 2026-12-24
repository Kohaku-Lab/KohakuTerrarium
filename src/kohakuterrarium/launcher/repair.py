"""Reinstall the release shipped with the shell, without needing a working release.

The shell runs this with its own interpreter while the backend is stopped. Progress
goes to stdout as JSON lines; the last line is the result.
"""

import json
import sys

from kohakuterrarium.launcher.package_install import PackageInstall, package_install
from kohakuterrarium.launcher.sidecar import emit_progress, for_the_shell
from kohakuterrarium.launcher.tree_ops import TreeOpError
from kohakuterrarium.launcher.trouble import words
from kohakuterrarium.launcher.trouble.kinds import said, trouble_of
from kohakuterrarium.launcher.update_runner import (
    UpdateResult,
    package_release,
    reset,
)


def _repair_package(package: PackageInstall) -> UpdateResult:
    """Unpack the package's release again; its own files only its manager may replace."""
    if package.in_place:
        return UpdateResult(ok=False, trouble=words.NO_RELEASE)
    try:
        tree = package_release(package, emit_progress, fresh=True)
    except TreeOpError as e:
        return UpdateResult(ok=False, error=str(e), trouble=trouble_of(e))
    return UpdateResult(ok=True, version=tree.name)


def main() -> int:
    package = package_install()
    result = _repair_package(package) if package else reset(emit_progress)
    error = result.error
    if result.trouble:
        error = for_the_shell(said(result.trouble, package), result.error)
    print(
        json.dumps({"ok": result.ok, "version": result.version, "error": error}),
        flush=True,
    )
    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(main())
