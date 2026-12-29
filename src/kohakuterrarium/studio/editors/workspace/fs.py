"""Local filesystem workspace implementation.

Reads and writes ``<root>/creatures`` and ``<root>/modules`` while enforcing
name and containment checks through ``sanitize_name`` and ``ensure_in_root``.
The public surface implements the ``Workspace`` protocol; manifest, sidecar,
code-generation, and inheritance concerns remain delegated to sibling modules.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import PackageError
from kohakuterrarium.packages.installed.record import changes_on_update
from kohakuterrarium.packages.locations import read_link
from kohakuterrarium.packages.resolve import resolve_any_path
from kohakuterrarium.packages.walk import package_snapshot
from kohakuterrarium.studio.catalog.catalog_sources import load_workspace_manifest
from kohakuterrarium.studio.catalog.packages.scan import (
    invalidate_scan_caches,
    package_ref,
)
from kohakuterrarium.studio.editors import creatures_crud, modules_crud
from kohakuterrarium.studio.editors.codegen.module_class import (
    class_of_module,
    loadable_names,
)
from kohakuterrarium.studio.editors.workspace import wiring as workspace_wiring
from kohakuterrarium.studio.editors.creature_files import own_files
from kohakuterrarium.studio.editors.utils_paths import (
    ensure_in_root,
    free_name,
    sanitize_name,
)
from kohakuterrarium.studio.editors.workspace.manifest import (
    KNOWN_KINDS,
    compute_effective,
    detect_class_name,
    file_description,
    find_module_file,
    forget_file,
    list_creature,
    load_sidecar_doc,
    modules_summary,
    read_sidecar_schema,
    sync_manifest_entry,
)
from kohakuterrarium.studio.editors.workspace.package import make_package
from kohakuterrarium.studio.editors.yaml.creature import load_creature_file
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.atomic import read_all
from kohakuterrarium.utils.wording.language import other_languages
from kohakuterrarium.utils.logging import get_logger

in_all_languages = deferred("kohakuterrarium.core.config.words:in_all_languages")

logger = get_logger(__name__)


def _unread(why: Exception) -> dict[str, Any]:
    """What a list says of a config it cannot read, ``said`` in the page's languages."""
    error = f"parse failed: {why}"
    return {"error": error, "said": in_all_languages(error)}


def _members(recipe: dict) -> list[dict]:
    """Every creature a recipe names, its root first."""
    creatures = recipe.get("creatures")
    listed = [recipe.get("root"), *(creatures if isinstance(creatures, list) else [])]
    return [one for one in listed if isinstance(one, dict)]


@dataclass
class LocalWorkspace:
    """Provide filesystem-backed creature and module editing.

    :meth:`open` requires an existing directory. Creature and module
    subdirectories are created lazily by save operations.
    """

    root_path: Path

    @classmethod
    def open(cls, root: str | Path) -> "LocalWorkspace":
        p = Path(root).expanduser().resolve()
        if not p.exists():
            raise FileNotFoundError(f"workspace not found: {p}")
        if not p.is_dir():
            raise NotADirectoryError(str(p))
        return cls(root_path=p)

    @property
    def root(self) -> str:
        return str(self.root_path)

    @property
    def creatures_dir(self) -> Path:
        return self.root_path / "creatures"

    @property
    def modules_dir(self) -> Path:
        return self.root_path / "modules"

    def module_kind_dir(self, kind: str) -> Path:
        if kind not in KNOWN_KINDS:
            raise ValueError(f"unknown module kind: {kind!r}")
        return self.modules_dir / kind

    def ref_prefix(self) -> str | None:
        """The ``@pkg`` reference of the root, or None outside every package."""
        return package_ref(self.root_path)

    def package(self) -> dict | None:
        """The installed package the root belongs to; None for a folder or a project."""
        name = (self.ref_prefix() or "")[1:].partition("/")[0]
        if not name:
            return None
        linked = read_link(name) is not None
        return {"name": name, "on_update": changes_on_update(name), "linked": linked}

    def make_package(self, name: str, folder: str, parts: list[str]) -> dict:
        """Make a package of ``parts``; see :mod:`.package`."""
        return make_package(self, name, folder, parts)

    def ref_for(self, path: Path, prefix: str | None) -> str:
        """The reference a config uses for ``path``: ``@pkg/rel`` or absolute."""
        if prefix is None:
            return str(path)
        return f"{prefix}/{path.relative_to(self.root_path).as_posix()}"

    def summary(self) -> dict:
        """Everything Studio lists for the workspace.

        Every module file the workspace owns (in ``modules/<kind>/`` or
        declared by its manifest) carries its ``ref`` and ``users``.
        """
        with package_snapshot():
            prefix = self.ref_prefix()
            modules = {
                kind: modules_summary(self, kind, self.list_modules(kind))
                for kind in KNOWN_KINDS
            }
            own = {
                kind: [m for m in entries if m.get("editable") and m.get("path")]
                for kind, entries in modules.items()
            }
            users = workspace_wiring.users_by_file(self, own)
            for kind, entries in own.items():
                for m in entries:
                    key = workspace_wiring.module_file_key(self, kind, m)
                    m["users"] = users[key]
                    m.setdefault("ref", self.ref_for(key[1], prefix))
            return {
                "root": self.root,
                "ref_prefix": prefix,
                "is_project": prefix == "@",
                "creatures": self.list_creatures(),
                "terrariums": self.list_terrariums(),
                "modules": modules,
            }

    def list_terrariums(self) -> list[dict]:
        """Recipe folders under ``terrariums/`` (a ``terrarium.yaml`` each)."""
        folder = self.root_path / "terrariums"
        if not folder.is_dir():
            return []
        prefix = self.ref_prefix()
        declared = {
            str(e.get("path", "")).strip("/"): e
            for e in load_workspace_manifest(self).get("terrariums") or []
            if isinstance(e, dict)
        }
        results: list[dict] = []
        for child in sorted(p for p in folder.iterdir() if p.is_dir()):
            listed = declared.get(f"terrariums/{child.name}", {})
            cfg = next(
                (
                    child / f
                    for f in ("terrarium.yaml", "terrarium.yml")
                    if (child / f).exists()
                ),
                None,
            )
            if cfg is None:
                continue
            try:
                data = load_creature_file(cfg)
            except Exception as e:
                data = _unread(e)
            body = (
                data.get("terrarium")
                if isinstance(data.get("terrarium"), dict)
                else data
            )
            creatures, members = body.get("creatures") or [], _members(body)
            results.append(
                {
                    "name": body.get("name") or child.name,
                    "path": str(child),
                    "ref": self.ref_for(child, prefix),
                    **_what_for(body, listed),
                    "creatures": len(creatures) if isinstance(creatures, list) else 0,
                    "members": [str(one.get("name") or "root") for one in members],
                    "of_creatures": _made_of(child, members),
                    **{key: data[key] for key in ("error", "said") if key in data},
                }
            )
        return results

    def list_creatures(self) -> list[dict]:
        if not self.creatures_dir.is_dir():
            return []
        prefix = self.ref_prefix()
        declared = {
            str(e.get("path", "")).strip("/"): e
            for e in load_workspace_manifest(self).get("creatures") or []
            if isinstance(e, dict)
        }
        results: list[dict] = []
        for child in sorted(self.creatures_dir.iterdir()):
            if not child.is_dir():
                continue
            cfg = find_config_file(child)
            if cfg is None:
                continue
            try:
                data = load_creature_file(cfg)
            except Exception as e:
                logger.warning(
                    "creature config parse failed", path=str(cfg), error=str(e)
                )
                results.append(
                    {
                        "name": child.name,
                        "folder": child.name,
                        "path": str(child),
                        "ref": self.ref_for(child, prefix),
                        "description": "",
                        "base_config": None,
                        **_unread(e),
                    }
                )
                continue
            results.append(
                {
                    "name": data.get("name", child.name),
                    "folder": child.name,
                    "path": str(child),
                    "ref": self.ref_for(child, prefix),
                    **_what_for(data, declared.get(f"creatures/{child.name}", {})),
                    "base_config": data.get("base_config"),
                }
            )
        return results

    def load_creature(self, name: str) -> dict:
        name = sanitize_name(name)
        creature_dir = self.creatures_dir / name
        cfg_path = find_config_file(creature_dir)
        if cfg_path is None:
            raise FileNotFoundError(name)
        # Before the rest is read: what changes meanwhile then counts as not seen.
        state = self._state_of(name)
        data = load_creature_file(cfg_path)
        prompts, files = _collect_prompts(creature_dir), own_files(creature_dir)
        return {
            "name": name,
            "path": str(creature_dir),
            "state": state,
            "config": _coerce_plain(data),
            "prompts": prompts,
            "files": [one.relative_to(creature_dir).as_posix() for one in files],
            "effective": compute_effective(cfg_path, data),
        }

    def scaffold_creature(self, name: str, base: str | None, **seed: Any) -> dict:
        """Create a creature; ``seed`` is starter / description / purpose / model."""
        creatures_crud.scaffold_creature(self.creatures_dir, name, base, **seed)
        return self._listed(name)

    def creature_made(self, name: str) -> None:
        """Put a creature that was made just now into the lists."""
        list_creature(self.root_path, name)
        invalidate_scan_caches()

    def _listed(self, name: str) -> dict:
        self.creature_made(name)
        return self.load_creature(name)

    def fork_creature(self, name: str, source: str) -> dict:
        """Copy the creature at ``source`` (a folder or ``@pkg/...``) in as ``name``."""
        creatures_crud.fork_creature(
            self.creatures_dir, name, resolve_any_path(source).expanduser().resolve()
        )
        return self._listed(name)

    def take_copy(self, source: "LocalWorkspace", name: str) -> dict:
        """Copy the creature ``name`` of ``source`` in, under a name that is free here."""
        folder = source.load_creature(name)["path"]
        free = free_name(name, lambda new: (self.creatures_dir / new).exists())
        return self.fork_creature(free, folder)

    def _state_of(self, name: str) -> str:
        """Another text for every content of the files of a creature, empty for none."""
        folder = self.creatures_dir / sanitize_name(name)
        if (config := find_config_file(folder)) is None:
            return ""
        return creatures_crud.state_of(read_all(config), _collect_prompts(folder))

    def save_creature(self, name: str, body: dict) -> dict:
        creatures_crud.save_creature(
            self.creatures_dir, name, body, now=self._state_of(name)
        )
        invalidate_scan_caches()
        return self.load_creature(name)

    def rename_creature(self, name: str, new_name: str, description: str = "") -> Path:
        """Give a creature another name; its folder under it."""
        folder = creatures_crud.rename_creature(
            self.creatures_dir, name, new_name, description
        )
        if new_name != name:
            list_creature(self.root_path, name, listed=False)
            list_creature(self.root_path, new_name)
        invalidate_scan_caches()
        return folder

    def delete_creature(self, name: str) -> None:
        creatures_crud.delete_creature(self.creatures_dir, name)
        list_creature(self.root_path, name, listed=False)
        invalidate_scan_caches()

    def read_prompt(self, creature: str, rel: str) -> str:
        creature = sanitize_name(creature)
        creature_dir = self.creatures_dir / creature
        if not creature_dir.is_dir():
            raise FileNotFoundError(creature)
        target = ensure_in_root(creature_dir, rel)
        if not target.exists():
            raise FileNotFoundError(str(target))
        return read_all(target, encoding="utf-8")

    def write_prompt(self, creature: str, rel: str, body: str) -> None:
        creatures_crud.write_prompt(self.creatures_dir, creature, rel, body)

    def list_modules(self, kind: str) -> list[dict]:
        kind_dir = self.module_kind_dir(kind)
        if not kind_dir.is_dir():
            return []
        prefix = self.ref_prefix()
        results: list[dict] = []
        for child in sorted(kind_dir.iterdir()):
            if child.is_file() and child.suffix in (".py", ".yaml", ".yml"):
                results.append(
                    {
                        "kind": kind,
                        "name": child.stem,
                        "path": str(child.relative_to(self.root_path)).replace(
                            "\\", "/"
                        ),
                        "ref": self.ref_for(child, prefix),
                        "description": file_description(child, kind),
                    }
                )
        return results

    def load_module(self, kind: str, name: str) -> dict:
        name = sanitize_name(name)
        path = self._find_module_file(kind, name)
        if path is None:
            raise FileNotFoundError(f"{kind}/{name}")

        schema = read_sidecar_schema(path) if kind == "plugins" else None
        source = read_all(path, encoding="utf-8")
        return {
            **modules_crud.read_module(kind, source, schema, self._class(kind, name)),
            "kind": kind,
            "name": name,
            "path": str(path.relative_to(self.root_path)).replace("\\", "/"),
        }

    def view_module(self, kind: str, name: str, data: dict) -> dict:
        """Unsaved ``data`` as source and as form; see ``modules_crud``."""
        path = self._find_module_file(kind, sanitize_name(name))
        declared = self._class(kind, name) if path is not None else ""
        return modules_crud.view_module(kind, name, data, path, declared)

    def scaffold_module(
        self,
        kind: str,
        name: str,
        template: str | None,
        plug_into: list[str] | None = None,
        description: str = "",
    ) -> dict:
        missing = [
            c
            for c in plug_into or []
            if find_config_file(self.creatures_dir / sanitize_name(c)) is None
        ]
        if missing:
            raise FileNotFoundError(", ".join(missing))
        modules_crud.scaffold_module(
            self.module_kind_dir(kind), kind, name, template, description
        )
        if plug_into:
            self.plug_module(kind, name, plug_into)
        return self.load_module(kind, name)

    def module_wiring(self, kind: str, name: str) -> dict:
        return workspace_wiring.module_wiring(self, kind, name)

    def loads_as_copy(self, kind: str, name: str) -> bool:
        return workspace_wiring.loads_as_copy(self, kind, name)

    def module_users(self, kind: str, name: str) -> list[str]:
        return workspace_wiring.module_users(self, kind, name)

    def plug_module(self, kind: str, name: str, creatures: list[str]) -> list[str]:
        return workspace_wiring.plug_module(self, kind, name, creatures)

    def unplug_module(self, kind: str, name: str, creatures: list[str]) -> list[str]:
        return workspace_wiring.unplug_module(self, kind, name, creatures)

    def take_module_copy(self, source: "LocalWorkspace", kind: str, name: str) -> dict:
        """Copy the module ``kind/name`` of ``source`` in, under a name that is free here."""
        path = source._find_module_file(kind, sanitize_name(name))
        if path is None:
            raise FileNotFoundError(f"{kind}/{name}")
        free = free_name(
            name, lambda new: self._find_module_file(kind, new) is not None
        )
        modules_crud.copy_module(path, self.module_kind_dir(kind), free)
        self._keep_class(kind, free, source._class(kind, name))
        invalidate_scan_caches()
        return self.load_module(kind, free)

    def parts(self) -> list[dict]:
        """What of the workspace can be copied: ``{kind, name, path}``, creatures too.

        A module also says whether its copy loads by itself (``copy_loads``).
        """
        with package_snapshot():
            creatures = [
                {"kind": "creatures", "name": Path(c["path"]).name, "path": c["path"]}
                for c in self.list_creatures()
            ]
            modules = [
                {
                    "kind": kind,
                    "name": m["name"],
                    "path": self.root_path / m["path"],
                    "copy_loads": self.loads_as_copy(kind, m["name"]),
                }
                for kind in KNOWN_KINDS
                for m in modules_summary(self, kind, self.list_modules(kind))
                if m.get("editable") and m.get("path")
            ]
        return [
            {**p, "path": Path(p["path"]).relative_to(self.root_path).as_posix()}
            for p in creatures + modules
        ]

    def save_module(self, kind: str, name: str, data: dict) -> dict:
        kind_dir = self.module_kind_dir(kind)
        existing = self._find_module_file(kind, sanitize_name(name))
        fallback = kind_dir / f"{sanitize_name(name)}.py"
        declared = self._class(kind, name) if existing is not None else ""
        was_here = existing is not None and declared in _class_names(existing)
        path = modules_crud.save_module(
            kind,
            name,
            data,
            existing_path=existing,
            fallback_path=fallback,
            declared=declared,
        )
        if was_here and declared not in _class_names(path):
            new = (data.get("form") or {}).get("class_name")
            self._keep_class(
                kind, name, class_of_module(read_all(path, encoding="utf-8"), kind, new)
            )
        return self.load_module(kind, name)

    def _class(self, kind: str, name: str) -> str:
        return workspace_wiring.declared_class(self, kind, sanitize_name(name))

    def _keep_class(self, kind: str, name: str, class_name: str | None) -> None:
        """Let the manifest name ``class_name`` when the file alone does not tell it."""
        path = self._find_module_file(kind, name)
        if class_name not in _class_names(path):
            return
        if self._class(kind, name) or detect_class_name(path, kind) != class_name:
            sync_manifest_entry(
                self.root_path, kind, name, path, KNOWN_KINDS, class_name
            )

    def delete_module(self, kind: str, name: str) -> None:
        path = self._find_module_file(kind, sanitize_name(name))
        modules_crud.delete_module(kind, name, path)
        forget_file(self.root_path, path)

    def load_module_doc(self, kind: str, name: str) -> dict:
        name = sanitize_name(name)
        py_path = self._find_module_file(kind, name)
        if py_path is None:
            raise FileNotFoundError(f"{kind}/{name}")
        return load_sidecar_doc(py_path, self.root_path)

    def save_module_doc(self, kind: str, name: str, content: str) -> dict:
        name = sanitize_name(name)
        py_path = self._find_module_file(kind, name)
        if py_path is None:
            raise FileNotFoundError(f"{kind}/{name}")
        modules_crud.save_module_doc(py_path, content)
        return self.load_module_doc(kind, name)

    def sync_manifest(self, kind: str, name: str) -> dict:
        name = sanitize_name(name)
        py_path = self._find_module_file(kind, name)
        if py_path is None:
            raise FileNotFoundError(f"{kind}/{name}")
        return sync_manifest_entry(self.root_path, kind, name, py_path, KNOWN_KINDS)

    def _find_module_file(self, kind: str, name: str) -> Path | None:
        return find_module_file(
            self.root_path, self.module_kind_dir(kind), kind, name, self
        )


def _made_of(team: Path, members: list[dict]) -> list[str]:
    """The folders of the creatures that the members of a recipe descend from."""
    refs = [one.get("base_config") or one.get("config") for one in members]
    found = []
    for ref in filter(None, map(str, refs)):
        try:
            place = resolve_any_path(ref) if ref.startswith("@") else team / ref
        except PackageError:
            continue
        found.append(str(place.resolve()))
    return sorted(set(found))


def _class_names(path: Path) -> set[str]:
    return loadable_names(read_all(path, encoding="utf-8"))


def find_config_file(creature_dir: Path) -> Path | None:
    for name in ("config.yaml", "config.yml"):
        p = creature_dir / name
        if p.exists():
            return p
    return None


def _collect_prompts(creature_dir: Path) -> dict[str, str]:
    prompts: dict[str, str] = {}
    prompts_dir = creature_dir / "prompts"
    if not prompts_dir.is_dir():
        return prompts
    for p in sorted(prompts_dir.rglob("*")):
        if p.is_file() and p.suffix.lower() in (".md", ".txt"):
            rel = p.relative_to(creature_dir).as_posix()
            try:
                prompts[rel] = read_all(p, encoding="utf-8")
            except Exception:
                continue
    return prompts


def creature_texts(creature_dir: Path) -> tuple[dict[str, Any], dict[str, str]]:
    """The config of the creature in ``creature_dir`` as its file has it, and its prompts."""
    config = find_config_file(creature_dir)
    data = load_creature_file(config) if config is not None else {}
    return _coerce_plain(data), _collect_prompts(creature_dir)


def _coerce_plain(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _coerce_plain(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_coerce_plain(v) for v in obj]
    return obj


def _what_for(own: dict, declared: dict) -> dict:
    """The description a config has, else the one its package gives, in every language."""
    said = own.get("description") or ""
    given = declared.get("description") or ""
    words = other_languages(declared if said in ("", given) else own)
    return {"description": said or given, "description_i18n": words}
