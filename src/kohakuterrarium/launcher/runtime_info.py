"""Describe the managed release trees for display."""

from typing import Any

from kohakuterrarium.launcher.package_install import PackageInstall, package_install
from kohakuterrarium.launcher.paths import runtime_dir, version_dir
from kohakuterrarium.launcher.tree_ops import (
    ActivePointer,
    TreeOpError,
    list_installed_versions,
    read_active_pointer,
    read_manifest,
    runs_here,
)
from kohakuterrarium.launcher.update_runner import (
    bundled_version,
    comes_unasked,
    package_release,
)
from kohakuterrarium.launcher.versions import is_newer


def _public(pointer: ActivePointer) -> dict[str, str]:
    return {
        "version": pointer.version,
        "build_id": pointer.build_id,
        "installed_at": pointer.installed_at,
    }


def describe_package(package: PackageInstall) -> dict[str, Any]:
    """Who installed KT and the commands that update or repair it, each empty where KT does
    not know it; ``repairs_itself``: KT can lay its files again without the package manager;
    ``add_source`` adds our source, when the package manager does not have it."""
    return {
        "manager": package.called,
        "package": package.package,
        "update": package.update_command(),
        "repair": package.repair_command() if package.in_place else None,
        "repairs_itself": not package.in_place,
        "add_source": package.add_source_command(),
    }


def package_pointer(package: PackageInstall) -> ActivePointer | None:
    """The release ``package`` runs, in the form of an active pointer."""
    try:
        said = read_manifest(package_release(package))
    except TreeOpError:
        return None
    return ActivePointer(
        version=str(said.get("version") or ""),
        build_id=str(said.get("build_id") or ""),
        installed_at=str(said.get("generated_at") or ""),
    )


def describe() -> dict[str, Any]:
    """Return the active release, every installed one and the release shipped with the shell.

    ``bundled_newer`` is true when the shipped release would replace the active
    one at the next start. Of an install by a package manager only its own release counts.
    """
    package = package_install()
    if package is not None:
        active = package_pointer(package)
        return {
            "active": _public(active) if active is not None else None,
            "installed": [],
            "bundled": None,
            "bundled_newer": False,
            "runtime_dir": str(package.root),
            "package": describe_package(package),
        }
    active = read_active_pointer()
    shipped = bundled_version()
    return {
        "active": _public(active) if active is not None else None,
        "installed": [
            {
                **_public(pointer),
                "active": active is not None and pointer.version == active.version,
            }
            for pointer in list_installed_versions()
        ],
        "bundled": shipped,
        "bundled_newer": shipped is not None
        and (
            active is None
            or not runs_here(version_dir(active.version))
            or (is_newer(shipped, active.version) and comes_unasked(shipped))
        ),
        "runtime_dir": str(runtime_dir()),
        "package": None,
    }
