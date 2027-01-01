"""Canonical creature/terrarium catalog scanner.

Defines the shared discovery rules for creatures and terrariums visible to the
current installation. Installed package manifests and optional local directories
are projected into common :class:`CatalogEntry` records, from which CLI and HTTP
adapters derive their required payload shapes.

Resolved absolute paths are the identity boundary, preventing editable package
links or overlapping local directories from producing duplicate entries.
"""

import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.packages.locations import packages_dir
from kohakuterrarium.packages.resolve import package_ref as _package_ref
from kohakuterrarium.packages.resolve import package_root_map
from kohakuterrarium.packages.walk import list_packages, manifest_entry_rel_path
from kohakuterrarium.utils.file.atomic import read_all
from kohakuterrarium.utils.file.look import one_look
from kohakuterrarium.utils.wording.language import other_languages

# Repeated dashboard discovery should not reparse every YAML file. A short TTL
# limits that cost while explicit mutation paths invalidate caches immediately.
_SCAN_CACHE_TTL = 10.0
_creatures_cache: tuple[list[dict], float, tuple[str, ...]] | None = None
_terrariums_cache: tuple[list[dict], float, tuple[str, ...]] | None = None


def _cache_key(base_dirs: list[Path]) -> tuple[str, ...]:
    return tuple(map(str, (packages_dir(), *base_dirs)))


def invalidate_scan_caches() -> None:
    """Invalidate cached directory scans after catalog-affecting mutations."""
    global _creatures_cache, _terrariums_cache
    _creatures_cache = None
    _terrariums_cache = None


@dataclass
class CatalogEntry:
    """Canonical discovery record from which consumer payloads are projected."""

    name: str
    type: str  # Restricted to the two catalog entity kinds.
    path: Path
    description: str = ""
    # The description in other languages, by language.
    description_i18n: dict[str, str] = field(default_factory=dict)
    model: str = ""
    tools: list[str] = field(default_factory=list)
    creatures: list[str] = field(default_factory=list)  # Populated for terrariums.
    source: str = ""  # Originating package name or the local workspace.

    def described(self, language: str) -> str:
        """What it is for, in ``language`` where that is known."""
        return self.description_i18n.get(language) or self.description

    def as_registry_dict(self) -> dict:
        """Project the rich registry payload, including discovery origin."""
        d: dict = {
            "name": self.name,
            "type": self.type,
            "description": self.description,
            "description_i18n": dict(self.description_i18n),
            "model": self.model,
            "tools": list(self.tools),
            "path": str(self.path),
            "source": self.source,
        }
        if self.type == "terrarium":
            d["creatures"] = list(self.creatures)
        return d


def manifest_entry_description(entry) -> str:
    """What the manifest says an entry is for, or an empty string."""
    said = entry.get("description") if isinstance(entry, dict) else ""
    return said if isinstance(said, str) else ""


def _build_package_root_map() -> dict[str, str]:
    """Map resolved package roots to names for portable reference rendering."""
    return package_root_map()


def to_ref(path: Path, package_roots: dict[str, str]) -> str:
    """Render package-contained paths as portable ``@pkg/...`` references.

    Paths outside installed packages remain filesystem paths.
    """
    return _package_ref(path, package_roots) or str(path)


def package_ref(path: Path) -> str | None:
    """The ``@pkg/...`` reference of ``path``, or None outside every package."""
    return _package_ref(path)


def _parse_creature_detail(config_dir: Path) -> CatalogEntry | None:
    """Parse a creature directory, falling back to basic YAML metadata.

    Full config loading provides normalized model and tool data. Raw YAML keeps a
    partially valid creature discoverable when deeper validation fails.
    """
    config_file = config_dir / "config.yaml"
    if not config_file.exists():
        config_file = config_dir / "config.yml"
    if not config_file.exists():
        return None

    try:
        cfg = load_agent_config(config_dir)
        tools_list = [t.name for t in cfg.tools]
        return CatalogEntry(
            name=cfg.name,
            type="creature",
            path=config_dir,
            description=creature_in(config_dir)["description"] or "",
            model=cfg.model,
            tools=tools_list,
        )
    except Exception as e:
        # Discovery tolerates validation failures when basic manifest metadata is
        # still readable.
        _ = e  # Retain the broad failure for the fallback boundary.
        try:
            data = yaml.safe_load(read_all(config_file, encoding="utf-8"))
            return CatalogEntry(
                name=data.get("name", config_dir.name),
                type="creature",
                path=config_dir,
                description=data.get("description", ""),
                model=data.get("model", data.get("controller", {}).get("model", "")),
                tools=[
                    t if isinstance(t, str) else t.get("name", "")
                    for t in data.get("tools", [])
                ],
            )
        except Exception as e:
            _ = e  # An unreadable config is not a discoverable entry.
            return None


def _parse_terrarium_detail(config_dir: Path) -> CatalogEntry | None:
    """Parse a terrarium directory into a catalog entry when readable."""
    config_file = config_dir / "terrarium.yaml"
    if not config_file.exists():
        config_file = config_dir / "terrarium.yml"
    if not config_file.exists():
        return None

    try:
        data = yaml.safe_load(read_all(config_file, encoding="utf-8"))
        terrarium = data.get("terrarium", data)
        creatures = terrarium.get("creatures", [])
        creature_names = [c.get("name", "") for c in creatures if isinstance(c, dict)]
        return CatalogEntry(
            name=terrarium.get("name", config_dir.name),
            type="terrarium",
            path=config_dir,
            description=terrarium.get("description", ""),
            creatures=creature_names,
        )
    except Exception as e:
        _ = e  # An unreadable terrarium is not a discoverable entry.
        return None


def creature_in(config_dir: Path) -> dict:
    """Read minimal creature metadata without validating the full agent config.

    The directory name is a stable fallback when YAML is absent or malformed.
    """
    config_file = config_dir / "config.yaml"
    if not config_file.exists():
        config_file = config_dir / "config.yml"
    if not config_file.exists():
        return {"name": config_dir.name, "description": ""}
    try:
        data = yaml.safe_load(read_all(config_file, encoding="utf-8"))
        return {
            "name": data.get("name", config_dir.name),
            "description": data.get("description", ""),
        }
    except Exception as e:
        _ = e  # Preserve discoverability through the directory-name fallback.
        return {"name": config_dir.name, "description": ""}


def recipe_in(config_dir: Path) -> dict:
    """Raw-YAML-only terrarium parse used by ``api.routes.configs``."""
    config_file = config_dir / "terrarium.yaml"
    if not config_file.exists():
        config_file = config_dir / "terrarium.yml"
    if not config_file.exists():
        return {"name": config_dir.name, "description": ""}
    try:
        data = yaml.safe_load(read_all(config_file, encoding="utf-8"))
        terrarium = data.get("terrarium", data)
        return {
            "name": terrarium.get("name", config_dir.name),
            "description": terrarium.get("description", ""),
        }
    except Exception as e:
        _ = e  # Preserve discoverability through the directory-name fallback.
        return {"name": config_dir.name, "description": ""}


@one_look()
def scan_catalog() -> list[CatalogEntry]:
    """Return visible package and workspace creatures and terrariums.

    Resolved-path deduplication collapses editable links and overlapping local
    scans. Entries without a usable name are excluded.
    """
    results: list[CatalogEntry] = []
    seen_paths: set[str] = set()

    def _add_creature(config_dir: Path, source: str = "", listed: Any = None) -> None:
        key = str(config_dir.resolve())
        if key in seen_paths:
            return
        seen_paths.add(key)
        entry = _parse_creature_detail(config_dir)
        if entry is not None:
            entry.source = source
            entry.description = entry.description or manifest_entry_description(listed)
            entry.description_i18n = other_languages(listed)
            results.append(entry)

    def _add_terrarium(config_dir: Path, source: str = "", listed: Any = None) -> None:
        key = str(config_dir.resolve())
        if key in seen_paths:
            return
        seen_paths.add(key)
        entry = _parse_terrarium_detail(config_dir)
        if entry is not None:
            entry.source = source
            entry.description = entry.description or manifest_entry_description(listed)
            entry.description_i18n = other_languages(listed)
            results.append(entry)

    # Manifest declarations define package visibility, including editable installs.
    for pkg in list_packages():
        pkg_path = Path(pkg["path"])
        pkg_name = pkg["name"] or "project"
        for c in pkg.get("creatures", []):
            rel = manifest_entry_rel_path(c, "creatures")
            if rel:
                _add_creature(pkg_path / rel, source=pkg_name, listed=c)
        for t in pkg.get("terrariums", []):
            rel = manifest_entry_rel_path(t, "terrariums")
            if rel:
                _add_terrarium(pkg_path / rel, source=pkg_name, listed=t)

    # Conventional workspace directories supplement installed package entries.
    cwd = Path.cwd()
    for creatures_dir in [cwd / "creatures"]:
        if creatures_dir.is_dir():
            for child in sorted(creatures_dir.iterdir()):
                if child.is_dir():
                    _add_creature(child, source="local")

    for terrariums_dir in [cwd / "terrariums"]:
        if terrariums_dir.is_dir():
            for child in sorted(terrariums_dir.iterdir()):
                if child.is_dir():
                    _add_terrarium(child, source="local")

    return [r for r in results if r.name]


def scan_worker_creatures() -> list[dict]:
    """Discover installed and local creatures on the current worker."""
    roots = [p for p in os.environ.get("KT_CREATURES_DIRS", "").split(",") if p.strip()]
    roots.extend(str(Path.cwd() / name) for name in ("creatures", "agents"))
    roots.extend(str(Path(pkg["path"]) / "creatures") for pkg in list_packages())
    return scan_creatures_in_dirs(dedupe_dirs(roots))


def scan_creatures_in_dirs(base_dirs: list[Path]) -> list[dict]:
    """Discover creature configs from package manifests and extra directories.

    Package discovery occurs at call time so runtime installs become visible
    without restart. Paths inside packages are rendered as ``@pkg/...`` refs, and
    resolved-path deduplication handles overlapping roots. Results are cached
    briefly by directory tuple; mutation paths invalidate the cache for immediate
    consistency.
    """
    global _creatures_cache
    key = _cache_key(base_dirs)
    now = time.time()
    if _creatures_cache is not None:
        cached_results, cached_at, cached_key = _creatures_cache
        if cached_key == key and now - cached_at < _SCAN_CACHE_TTL:
            return cached_results

    results: list[dict] = []
    seen: set[str] = set()
    package_roots = _build_package_root_map()

    def _emit(config_dir: Path, listed: Any = None) -> None:
        # Resolved paths unify package declarations, symlinks, and overlapping
        # configured roots under one identity.
        try:
            resolved = str(config_dir.resolve())
        except OSError:
            return
        if resolved in seen:
            return
        seen.add(resolved)
        config_file = config_dir / "config.yaml"
        if not config_file.exists():
            config_file = config_dir / "config.yml"
        if not config_file.exists():
            return
        minimal = creature_in(config_dir)
        results.append(
            {
                "name": minimal["name"],
                "path": to_ref(config_dir, package_roots),
                "description": minimal["description"]
                or manifest_entry_description(listed),
                "description_i18n": other_languages(listed),
            }
        )

    # Package manifests are the authoritative package discovery source shared
    # with the full catalog.
    for pkg in list_packages():
        pkg_path = Path(pkg["path"])
        for c in pkg.get("creatures", []):
            rel = manifest_entry_rel_path(c, "creatures")
            if not rel:
                continue
            _emit(pkg_path / rel, c)

    # Additional roots support workspace and environment-specific discovery;
    # each direct child is a candidate creature directory.
    for base_dir in base_dirs:
        if not base_dir.is_dir():
            continue
        for child in sorted(base_dir.iterdir()):
            if child.is_dir():
                _emit(child)

    _creatures_cache = (results, now, key)
    return results


def scan_terrariums_in_dirs(base_dirs: list[Path]) -> list[dict]:
    """Discover terrarium configs from package manifests and extra directories.

    This follows the same current-install visibility, path rendering,
    deduplication, and cache invalidation rules as creature discovery.
    """
    global _terrariums_cache
    key = _cache_key(base_dirs)
    now = time.time()
    if _terrariums_cache is not None:
        cached_results, cached_at, cached_key = _terrariums_cache
        if cached_key == key and now - cached_at < _SCAN_CACHE_TTL:
            return cached_results

    results: list[dict] = []
    seen: set[str] = set()
    package_roots = _build_package_root_map()

    def _emit(config_dir: Path, listed: Any = None) -> None:
        try:
            resolved = str(config_dir.resolve())
        except OSError:
            return
        if resolved in seen:
            return
        seen.add(resolved)
        config_file = config_dir / "terrarium.yaml"
        if not config_file.exists():
            config_file = config_dir / "terrarium.yml"
        if not config_file.exists():
            return
        minimal = recipe_in(config_dir)
        results.append(
            {
                "name": minimal["name"],
                "path": to_ref(config_dir, package_roots),
                "description": minimal["description"]
                or manifest_entry_description(listed),
                "description_i18n": other_languages(listed),
            }
        )

    # Package manifests are the authoritative package discovery source.
    for pkg in list_packages():
        pkg_path = Path(pkg["path"])
        for t in pkg.get("terrariums", []):
            rel = manifest_entry_rel_path(t, "terrariums")
            if not rel:
                continue
            _emit(pkg_path / rel, t)

    # Additional roots supplement package discovery with local terrariums.
    for base_dir in base_dirs:
        if not base_dir.is_dir():
            continue
        for child in sorted(base_dir.iterdir()):
            if child.is_dir():
                _emit(child)

    _terrariums_cache = (results, now, key)
    return results


def dedupe_dirs(dirs: list[str]) -> list[Path]:
    """Resolve directory paths and preserve the first occurrence of each."""
    seen: set[str] = set()
    out: list[Path] = []
    for d in dirs:
        p = Path(d).resolve()
        key = str(p)
        if key not in seen:
            out.append(p)
            seen.add(key)
    return out
