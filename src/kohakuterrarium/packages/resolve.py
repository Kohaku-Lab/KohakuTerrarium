"""``@pkg/path`` references and per-kind manifest resolvers.

This module owns the ``@`` *path-reference* grammar
(``@<package>[/sub/path]`` → filesystem path; the empty package name is
the local project, so ``@/sub/path``).  The marketplace
*install-spec* grammar (``@name`` / ``@name@version`` / ``@source/name``)
lives in :mod:`kohakuterrarium.packages.marketplace.marketplace` — the two look alike
but are routed by context: config loaders call :func:`resolve_any_path`,
installers call ``install_package_spec``.
"""

import sys
from pathlib import Path

from kohakuterrarium.errors import (
    PackageNotInstalledError,
    PackagePathNotFoundError,
    PackageRefError,
)
from kohakuterrarium.packages.installed.needed import named_in
from kohakuterrarium.packages.locations import (
    get_package_root,
    is_local_project,
    missing_link,
    project_dir,
)
from kohakuterrarium.packages.manifest import _load_manifest
from kohakuterrarium.packages.walk import list_packages
from kohakuterrarium.utils.file.look import once
from kohakuterrarium.utils.file.scope import share_of
from kohakuterrarium.utils.language import other_languages
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.moved import found_at
from kohakuterrarium.utils.secrets import hide_logins

logger = get_logger(__name__)


def package_root_map() -> dict[str, str]:
    """Map each resolved package root to its package name."""
    return dict(once("roots of the packages", _roots))


def _roots() -> dict[str, str]:
    return {str(Path(pkg["path"]).resolve()): pkg["name"] for pkg in list_packages()}


def package_ref(path: Path, roots: dict[str, str] | None = None) -> str | None:
    """Return the ``@pkg/...`` reference of ``path``, or None outside packages.

    The longest matching root wins, so a nested package does not inherit its
    parent's reference. The local project uses an empty package name.
    """
    mapping = package_root_map() if roots is None else roots
    share = share_of(path)
    if share and share not in map(share_of, mapping):
        # Looking at a file of another computer signs in there.
        return None
    resolved = path.resolve()
    best: str | None = None
    for root in mapping:
        if resolved.is_relative_to(root) and (best is None or len(root) > len(best)):
            best = root
    if best is None:
        return None
    relative = resolved.relative_to(best).as_posix()
    name = mapping[best]
    return f"@{name}/{relative}" if relative != "." else f"@{name}"


def resolve_package_path(ref: str) -> Path:
    """Resolve a ``@package/path`` reference to an absolute path.

    Args:
        ref: Reference like ``"@kt-biome/creatures/swe"``.  A bare
            ``"@pkg"`` resolves to the package root.  An empty package
            name is the local project: ``"@/creatures/x"``, and ``"@"``
            alone is its root.

    Returns:
        Absolute path to the resolved location.  Always inside the
        package root — ``..`` segments that would escape it are rejected.

    Raises:
        PackageRefError: Malformed reference (no ``@``, or a sub-path
            that escapes the package root).
        PackageNotInstalledError: The named package isn't installed, or
            the local project doesn't exist yet.
        PackagePathNotFoundError: Package exists, sub-path doesn't.
    """
    if not ref.startswith("@"):
        raise PackageRefError(f"Not a package reference (must start with @): {ref}")

    body = ref[1:]
    parts = body.split("/", 1)
    package_name = parts[0].strip()
    sub_path = parts[1] if len(parts) > 1 else ""

    pkg_root = get_package_root(package_name)
    if pkg_root is None:
        if is_local_project(package_name):
            raise PackageNotInstalledError(
                f"The local project does not exist yet ({project_dir()}); "
                f"open Studio or create it to use {ref!r}"
            )
        if (folder := missing_link(package_name)) is not None:
            raise PackageNotInstalledError(link_missing(package_name, folder))
        if source := _named_source(package_name):
            raise PackageNotInstalledError(
                f"Package not installed: {package_name}. Run: kt install {source}"
            )
        raise PackageNotInstalledError(
            f"Package not installed: {package_name}. "
            f"Run: kt install @{package_name} (marketplace) "
            "or kt install <url-or-path>"
        )

    pkg_root = pkg_root.resolve()
    resolved = (pkg_root / sub_path).resolve() if sub_path else pkg_root
    if not resolved.is_relative_to(pkg_root):
        raise PackageRefError(
            f"Reference escapes the package root: {ref!r} " f"(resolved to {resolved})"
        )
    if not resolved.exists():
        raise PackagePathNotFoundError(
            f"Path not found in package {package_name}: {sub_path}"
        )

    return resolved


def _named_source(name: str) -> str:
    """What installs the package ``name``, as an installed one that needs it says."""
    for package in list_packages():
        if name not in package.get("needs", ()):
            continue
        for one in named_in(_load_manifest(Path(package["path"]))):
            if one.name == name:
                return hide_logins(one.source)
    return ""


def resolve_any_path(path: str | Path) -> Path:
    """Resolve a user-supplied path *or* ``@pkg`` reference to a Path.

    The single chokepoint helper for every config-loading entry point
    (``load_agent_config``, ``load_terrarium_config``, ``ModuleLoader``):
    ``@``-prefixed strings go through :func:`resolve_package_path`,
    everything else becomes a ``Path`` with ``~`` expanded, or where that folder
    went when KT was moved.  A plain path need not exist — callers keep their
    own not-found handling.
    """
    if isinstance(path, str) and path.startswith("@"):
        return resolve_package_path(path)
    return found_at(Path(path).expanduser())


def link_missing(name: str, folder: str) -> str:
    """What is said about a package that is a link to a folder that is not there."""
    return (
        f"{name} is a link to {folder}, which is not there. If that folder was "
        f'moved, tell KT where it is: kt config moved "{folder}" NEW-FOLDER'
    )


def is_package_ref(path: str) -> bool:
    """Check if a path is a @package reference."""
    return isinstance(path, str) and path.startswith("@")


def ensure_package_importable(package_name: str) -> bool:
    """Add a package's root to sys.path so its Python modules are importable.

    Called before importing plugin/tool modules from a package.
    Returns True if the path was added (or already present).
    """
    pkg_root = get_package_root(package_name)
    if pkg_root is None:
        return False
    root_str = str(pkg_root)
    if root_str not in sys.path:
        sys.path.insert(0, root_str)
        logger.debug("Added package to sys.path", package=package_name, path=root_str)
    return True


def package_for_module(module_path: str) -> str | None:
    """Name of the installed package that ships the dotted ``module_path``, or None.

    Matches the top-level name against a ``<name>/`` folder or ``<name>.py``
    file in each installed package root; the local project is not searched.
    """
    top = module_path.split(".", 1)[0]
    if not top:
        return None
    for pkg in list_packages():
        name = pkg.get("name", "")
        root = get_package_root(name) if name else None
        if root is None:
            continue
        if (root / top).is_dir() or (root / f"{top}.py").is_file():
            return name
    return None


def ensure_module_importable(module_path: str) -> bool:
    """Put the root of the installed package that ships ``module_path`` on sys.path.

    Returns True when :func:`package_for_module` found a package root.
    """
    name = package_for_module(module_path)
    if name is None:
        return False
    return ensure_package_importable(name)


def declared_names(kind: str) -> list[str]:
    """The names that installed packages list under ``kind`` of their manifests.

    One that is only there to say what has replaced it is left out.
    """
    entries = (one for pkg in list_packages() for one in pkg.get(kind) or ())
    return [
        one["name"]
        for one in entries
        if isinstance(one, dict) and "name" in one and not one.get("replaced_by")
    ]


def declared_by(kind: str, name: str) -> tuple[str, dict] | None:
    """The first package that lists ``name`` under ``kind``, with that entry."""
    for pkg in list_packages():
        for entry in pkg.get(kind) or ():
            if isinstance(entry, dict) and entry.get("name") == name:
                return pkg.get("name", ""), entry
    return None


def described_by(kind: str, name: str, package: str = "") -> dict[str, str]:
    """What a manifest says of ``name`` in other languages; only that of ``package`` when given."""
    found = declared_by(kind, name)
    if found is None or package not in ("", found[0]):
        return {}
    return other_languages(found[1])


def resolve_package_tool(tool_name: str) -> tuple[str, str] | None:
    """Scan installed packages for a tool with the given name.

    Returns:
        (module_path, class_name) tuple if found, or None.
    """
    for pkg in list_packages():
        for tool_def in pkg.get("tools", []):
            if not isinstance(tool_def, dict):
                continue
            if tool_def.get("name") == tool_name:
                module_path = tool_def.get("module")
                class_name = tool_def.get("class") or tool_def.get("class_name")
                if module_path and class_name:
                    return (module_path, class_name)
    return None


def resolve_package_subagent(name: str) -> tuple[str, str | None] | None:
    """The module of a sub-agent that an installed package lists, and the object in it.

    Returns ``(module_path, config_name)``, or None. An entry need not name the object.
    """
    _package, entry = declared_by("subagents", name) or ("", {})
    return (entry["module"], entry.get("config")) if entry.get("module") else None


def _resolve_manifest_entry(
    kind: str,
    entry_name: str,
) -> tuple[str, str] | None:
    """Scan installed packages for a manifest entry of ``kind`` with the given name.

    Shared helper for :func:`resolve_package_io` and
    :func:`resolve_package_trigger`. Collisions (two packages exporting the
    same ``entry_name`` for the same ``kind``) raise ``ValueError`` with both
    package names listed — per cluster 1.1 of the extension-point decisions,
    io / trigger name clashes are a hard error at load time.

    Args:
        kind: Manifest field to scan (e.g. ``"io"`` or ``"triggers"``).
        entry_name: The short name requested by the agent config.

    Returns:
        ``(module_path, class_name)`` if exactly one package declares
        ``entry_name`` under ``kind``; ``None`` if no package declares it.

    Raises:
        ValueError: If more than one installed package declares the same
            ``entry_name`` under ``kind``.
    """
    matches: list[tuple[str, str, str]] = []  # (package_name, module, class)
    for pkg in list_packages():
        for entry in pkg.get(kind, []):
            if not isinstance(entry, dict):
                continue
            if entry.get("name") != entry_name:
                continue
            module_path = entry.get("module")
            class_name = entry.get("class") or entry.get("class_name")
            if not module_path or not class_name:
                continue
            matches.append((pkg.get("name", "?"), module_path, class_name))

    if not matches:
        return None
    if len(matches) > 1:
        conflicting = ", ".join(sorted({m[0] for m in matches}))
        raise ValueError(
            f"Collision for {kind} name {entry_name!r}: declared by packages "
            f"[{conflicting}]. Uninstall one or rename the entry in its "
            f"kohaku.yaml to resolve the conflict."
        )
    _, module_path, class_name = matches[0]
    return (module_path, class_name)


def resolve_package_io(io_name: str) -> tuple[str, str] | None:
    """Scan installed packages for an IO module with the given name.

    Looks up ``io:`` entries declared in each package's ``kohaku.yaml``.
    Collisions across packages raise ``ValueError`` at lookup time.

    Returns:
        (module_path, class_name) tuple if found, or None.
    """
    return _resolve_manifest_entry("io", io_name)


def resolve_package_trigger(trigger_name: str) -> tuple[str, str] | None:
    """Scan installed packages for a trigger module with the given name.

    Looks up ``triggers:`` entries declared in each package's ``kohaku.yaml``.
    Collisions across packages raise ``ValueError`` at lookup time.

    Returns:
        (module_path, class_name) tuple if found, or None.
    """
    return _resolve_manifest_entry("triggers", trigger_name)
