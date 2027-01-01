"""Workspace Protocol + manifest / sidecar / effective-config helpers.

Defines the dependency-injected workspace protocol and the manifest, sidecar,
and effective-configuration operations shared by workspace implementations.
"""

import json
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from kohakuterrarium.core.config.creature_servers import is_switch, servers_of
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.config.mcp_shapes import server_entries
from kohakuterrarium.packages.walk import manifest_entry_rel_path
from kohakuterrarium.studio.catalog.catalog_sources import (
    MANIFEST_KEYS,
    classify_io,
    dedupe_preserve_order,
    load_workspace_manifest,
    package_entries,
    workspace_manifest_entries,
)
from kohakuterrarium.studio.editors.codegen.module_class import (
    class_of_module,
    module_description,
)
from kohakuterrarium.studio.editors.starters.untouched import is_untouched
from kohakuterrarium.studio.editors.utils_paths import sanitize_name
from kohakuterrarium.studio.editors.workspace.gone import gone_parts
from kohakuterrarium.studio.editors.yaml.manifest import (
    append_entry,
    ensure_list,
    load_manifest,
    save_manifest,
)
from kohakuterrarium.utils.file.atomic import (
    read_all,
    write_user_text,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# What says when a schedule or a happening of a config fires.
_WHEN = ("daily_at", "hourly_at", "every_minutes", "what", "which", "between", "days")
KNOWN_KINDS = ("tools", "subagents", "triggers", "plugins", "inputs", "outputs")


@runtime_checkable
class Workspace(Protocol):
    """Protocol for a studio workspace (FS, remote server, …)."""

    root: str  # Human-readable workspace identity, usually a path.

    def list_creatures(self) -> list[dict]: ...
    def load_creature(self, name: str) -> dict: ...
    def save_creature(self, name: str, data: dict) -> dict: ...
    def scaffold_creature(self, name: str, base: str | None, **seed: Any) -> dict: ...

    def list_modules(self, kind: str) -> list[dict]: ...
    def load_module(self, kind: str, name: str) -> dict: ...
    def save_module(self, kind: str, name: str, data: dict) -> dict: ...
    def scaffold_module(
        self,
        kind: str,
        name: str,
        template: str | None,
        plug_into: list[str] | None = None,
        description: str = "",
    ) -> dict: ...

    def read_prompt(self, creature: str, rel: str) -> str: ...
    def write_prompt(self, creature: str, rel: str, body: str) -> None: ...


def compute_effective(cfg_path: Path, data: dict) -> dict:
    """Return a best-effort summary of the post-inheritance configuration.

    Core loading failures are represented by ``error`` so workspace reads remain
    available when a base package or reference is broken.
    """
    try:
        cfg = load_agent_config(cfg_path.parent)
    except Exception as e:
        return {"error": str(e)}

    # The core config omits lineage, so reconstruct the visible first hop from
    # raw configuration for display.
    chain: list[str] = []
    cur = data
    seen: set[str] = set()
    max_depth = 16
    while max_depth > 0:
        base = cur.get("base_config") if isinstance(cur, dict) else None
        if not base:
            break
        if base in seen:
            break
        seen.add(base)
        chain.append(base)
        # Only the first hop is available without reimplementing core resolution.
        break

    tools = [t.name for t in cfg.tools] if cfg.tools else []
    subagents = [s.name for s in cfg.subagents] if cfg.subagents else []
    return {
        "model": cfg.model or cfg.llm_profile or "",
        "tools": tools,
        "subagents": subagents,
        "inheritance_chain": chain,
        "gone": gone_parts(cfg, cfg_path.parent),
        **_told_facts(cfg_path, cfg, data),
    }


def _own_description(
    folder: Path, kind: str, module: str | None, class_name: str | None
) -> str:
    """What the code of a part in the creature or in its workspace says it does."""
    file = (folder / (module or "")).resolve()
    workspace = folder.parent.parent if folder.parent.name == "creatures" else folder
    if not file.is_relative_to(workspace.resolve()):
        return ""
    return file_description(file, kind, class_name)


def file_description(file: Path, kind: str, class_name: str | None = None) -> str:
    """What the code in ``file``, a module of ``kind``, says it is for, else ""."""
    if file.suffix != ".py" or not file.is_file():
        return ""
    source = read_all(file).decode("utf-8", "replace").replace("\r\n", "\n")
    return module_description(source, class_of_module(source, kind, class_name) or "")


def _own_parts(folder: Path, cfg: Any) -> dict[str, list[dict[str, str]]]:
    """The parts that were written for the creature, each with what it is for."""
    tools = [(t.name, "", t.module, t.class_name) for t in cfg.tools if _is_own(t.type)]
    subagents = [
        (s.name, s.description, s.module, s.config_name)
        for s in cfg.subagents
        if _is_own(s.type) or s.description
    ]
    plugins = [
        (str(p["name"]), "", p.get("module"), p.get("class") or p.get("class_name"))
        for p in cfg.plugins
        if p.get("name") and _is_own(p.get("type"))
    ]
    listed = {"tools": tools, "subagents": subagents, "plugins": plugins}
    return {
        f"own_{kind}": [
            {"name": name, "description": said or _own_description(folder, kind, *code)}
            for name, said, *code in rows
        ]
        for kind, rows in listed.items()
    }


def _is_own(kind: str | None) -> bool:
    return kind == "custom"


def _unwritten_prompt(folder: Path) -> str:
    """The prompt of the creature while it is still the one it started with, else ""."""
    file = folder / "prompts" / "system.md"
    if not file.is_file():
        return ""
    prompt = read_all(file).decode("utf-8", "replace").replace("\r\n", "\n")
    return prompt if is_untouched(prompt) else ""


def _told_facts(cfg_path: Path, cfg: Any, data: dict) -> dict:
    """What the page tells of a creature in words, with what it has from its base."""
    return {
        "reasoning_effort": cfg.reasoning_effort or "",
        "unwritten_prompt": _unwritten_prompt(cfg_path.parent),
        **_own_parts(cfg_path.parent, cfg),
        "wakers": [t.name for t in cfg.tools if t.type == "trigger"],
        "triggers": [
            {
                "type": t.type,
                "name": t.name or "",
                "interval": (t.options or {}).get("interval"),
                "channel": (t.options or {}).get("channel"),
                "prompt": t.prompt or "",
                **{
                    key: value
                    for key in _WHEN
                    if (value := (t.options or {}).get(key)) is not None
                },
            }
            for t in cfg.triggers
        ],
        "plugins": [str(p["name"]) for p in cfg.plugins if p.get("name")],
        "plugin_options": {
            str(p["name"]): p.get("options") or {} for p in cfg.plugins if p.get("name")
        },
        "mcp_servers": [str(m.get("name") or "") for m in cfg.mcp_servers],
        "mcp_off": _servers_off(cfg, data),
        "remembers": bool(cfg.memory.get("enabled", True)),
        "compacts": bool((cfg.compact or {}).get("enabled", True)),
    }


def _servers_off(cfg: Any, data: dict) -> list[str]:
    """The MCP servers that are off for the creature, before its own config turns any on
    or off."""
    own = server_entries(data.get("mcp_servers")) or []
    switched = {one["name"]: bool(one["enabled"]) for one in own if is_switch(one)}
    there = {name: one.enabled for name, one in servers_of(cfg).items()}
    return [name for name, on in there.items() if switched.get(name, not on)]


def load_sidecar_doc(py_path: Path, root_path: Path) -> dict:
    """Return a module documentation sidecar envelope.

    Missing sidecars produce empty content and ``exists=False`` so callers can
    offer creation without treating absence as an error.
    """
    sidecar = py_path.with_suffix(".md")
    content = read_all(sidecar, encoding="utf-8") if sidecar.exists() else ""
    return {
        "content": content,
        "path": str(sidecar.relative_to(root_path)).replace("\\", "/"),
        "exists": sidecar.exists(),
    }


def save_sidecar_doc(py_path: Path, content: str) -> None:
    """Write the sidecar ``.md`` next to *py_path*."""
    sidecar = py_path.with_suffix(".md")
    write_user_text(sidecar, content)


def read_sidecar_schema(py_path: Path) -> list | None:
    """Load a valid list from a module's ``.schema.json`` sidecar.

    Missing, malformed, and non-list sidecars return ``None`` so a later save can
    regenerate them.
    """
    sidecar = py_path.with_suffix(".schema.json")
    if not sidecar.is_file():
        return None
    try:
        data = json.loads(read_all(sidecar, encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, list) else None


def write_codegen_sidecars(cg: Any, form: dict, py_path: Path) -> None:
    """Write optional sidecars supplied by a code-generation module.

    Dot-prefixed suffixes replace the Python suffix; other suffixes append after
    the stem; None as content removes the file. Missing, failing, or invalid
    writers are treated as no sidecars.
    """
    writer = getattr(cg, "sidecar_files", None)
    if writer is None:
        return
    try:
        files = writer(form)
    except Exception:
        files = {}
    if not isinstance(files, dict):
        return
    for suffix, content in files.items():
        if content is not None and not isinstance(content, str):
            continue
        if suffix.startswith("."):
            target = py_path.with_suffix(suffix)
        else:
            target = py_path.parent / (py_path.stem + "." + suffix.lstrip("."))
        if content is None:
            target.unlink(missing_ok=True)
        else:
            write_user_text(target, content)


def _manifest_path(root_path: Path) -> Path:
    path, alt = root_path / "kohaku.yaml", root_path / "kohaku.yml"
    return alt if alt.exists() and not path.exists() else path


def _entry_of(seq: Any, kind: str, name: str) -> dict | None:
    """The entry of a module; inputs and outputs share a list and may share a name."""
    want = {"inputs": "input", "outputs": "output"}.get(kind)
    for entry in seq:
        if isinstance(entry, dict) and entry.get("name") == name:
            if want is None or classify_io(entry) == want:
                return entry
    return None


def list_creature(
    root_path: Path, name: str, *, listed: bool = True, kind: str = "creatures"
) -> None:
    """Keep the creature list of the manifest true after one is made or deleted.

    A manifest without such a list needs none: every folder below ``creatures/`` counts.
    With ``kind`` "terrariums" it is the list of the recipes.
    """
    manifest_path = _manifest_path(root_path)
    try:
        doc = load_manifest(manifest_path)
        entries = doc.get(kind)
    except Exception as e:
        logger.warning(
            "Cannot read the manifest", path=str(manifest_path), error=str(e)
        )
        return
    if not entries:
        return
    here = [
        entry
        for entry in entries
        if manifest_entry_rel_path(entry, kind) == f"{kind}/{name}"
    ]
    if listed == bool(here):
        return
    if listed:
        append_entry(ensure_list(doc, kind), {"name": name})
    for entry in here:
        entries.remove(entry)
    save_manifest(manifest_path, doc)


def _read_manifest(root_path: Path) -> Any | None:
    """The manifest to be changed; None without one that can be read."""
    manifest_path = _manifest_path(root_path)
    if not manifest_path.exists():
        return None
    try:
        return load_manifest(manifest_path)
    except Exception as e:
        logger.warning(
            "Cannot read the manifest", path=str(manifest_path), error=str(e)
        )
        return None


def take_off_list(root_path: Path, folder: str, place: Path) -> list[list[Any]]:
    """Take ``place`` out of the manifest; ``[key, entry]`` of each entry that was there.

    It is the folder of a creature or team below ``folder``, or with "" the file of a part.
    """
    if (doc := _read_manifest(root_path)) is None:
        return []
    rel = f"{folder}/{place.name}"
    dotted = "" if folder else module_dotted_path(root_path, place)
    gone = []
    for key in [folder] if folder else dict.fromkeys(MANIFEST_KEYS.values()):
        for entry in list(doc.get(key) or []):
            if folder:
                is_it = manifest_entry_rel_path(entry, folder) == rel
            else:
                is_it = isinstance(entry, dict) and entry.get("module") == dotted
            if is_it:
                doc[key].remove(entry)
                gone.append([key, json.loads(json.dumps(entry, default=str))])
    if gone:
        save_manifest(_manifest_path(root_path), doc)
    return gone


def parts_in_file(root_path: Path, file: Path) -> list[tuple[str, str]]:
    """``(kind, name)`` of every part that the manifest has from ``file``."""
    if (doc := _read_manifest(root_path)) is None:
        return []
    dotted = module_dotted_path(root_path, file)
    return [
        (kind, str(entry["name"]))
        for kind, key in MANIFEST_KEYS.items()
        for entry in doc.get(key) or []
        if isinstance(entry, dict) and entry.get("module") == dotted
        if entry.get("name")
    ]


def list_again(
    root_path: Path, gone: list[list[Any]], renamed: tuple[str, str] | None = None
) -> None:
    """Put the entries of :func:`take_off_list` back; ``renamed`` is the old and new name
    of the folder or file."""
    if not gone:
        return
    manifest_path = _manifest_path(root_path)
    doc = load_manifest(manifest_path)
    for key, entry in gone:
        entry = _under_another_name(entry, *renamed) if renamed else entry
        seq = ensure_list(doc, key)
        if isinstance(entry, dict):
            append_entry(seq, entry)
        else:
            seq.append(entry)
    save_manifest(manifest_path, doc)


def _under_another_name(entry: Any, old: str, new: str) -> Any:
    def changed(text: str, sign: str) -> str:
        head, between, last = text.rpartition(sign)
        return f"{head}{between}{new if last == old else last}"

    if isinstance(entry, str):
        return changed(entry, "/")
    signs = {"name": "/", "path": "/", "module": "."}
    return {
        key: changed(value, signs[key]) if key in signs else value
        for key, value in entry.items()
    }


def sync_manifest_entry(
    root_path: Path,
    kind: str,
    name: str,
    py_path: Path,
    known_kinds: tuple[str, ...],
    class_name: str | None = None,
) -> dict:
    """Idempotently add a resolved module to the workspace manifest.

    Existing comments and ordering are preserved. The result reports whether an
    entry was added and returns the effective manifest record. A given
    ``class_name`` is written into an entry that is there already, too.
    """
    name = sanitize_name(name)
    if kind not in known_kinds:
        raise ValueError(f"unknown module kind: {kind!r}")

    manifest_path = _manifest_path(root_path)
    doc = load_manifest(manifest_path)

    # New manifests require minimal package identity before module entries.
    if "name" not in doc:
        doc["name"] = root_path.name
    if "version" not in doc:
        doc["version"] = "0.1.0"

    manifest_key = MANIFEST_KEYS[kind]
    seq = ensure_list(doc, manifest_key)
    dotted = module_dotted_path(root_path, py_path)
    existing = _entry_of(seq, kind, name)
    if existing is not None and class_name is not None:
        existing.pop("class_name", None)
        existing.update({"module": dotted, "class": class_name})
        save_manifest(manifest_path, doc)
    class_name = class_name or detect_class_name(py_path, kind)

    rel_path = str(manifest_path.relative_to(root_path)).replace("\\", "/")
    if existing is not None:
        return {
            "ok": True,
            "added": False,
            "path": rel_path,
            "entry": dict(existing),
        }

    entry: dict = {"name": name, "module": dotted}
    if class_name is not None:
        entry["class"] = class_name
    append_entry(seq, entry)
    save_manifest(manifest_path, doc)
    return {
        "ok": True,
        "added": True,
        "path": rel_path,
        "entry": dict(entry),
    }


def module_dotted_path(root: Path, py_path: Path) -> str:
    """Convert a workspace-contained Python path to a dotted module path."""
    rel = py_path.relative_to(root)
    parts = list(rel.parts)
    if parts and parts[-1].endswith(".py"):
        parts[-1] = parts[-1][:-3]
    return ".".join(parts)


def resolve_manifest_path(root_path: Path, module: str | None) -> Path | None:
    """Resolve a dotted module only when its Python file is inside the workspace.

    Installed packages, absolute references, and parent escapes return ``None``
    because editors may modify only workspace-owned files.
    """
    if not module or not isinstance(module, str):
        return None
    if "/" in module or "\\" in module or not all(module.split(".")):
        # The path of a file, not a dotted module.
        return None
    candidate = root_path / (module.replace(".", "/") + ".py")
    try:
        resolved = candidate.resolve()
        root = root_path.resolve()
    except OSError:
        return None
    if not resolved.is_file():
        return None
    if root != resolved and root not in resolved.parents:
        return None
    return resolved


def find_module_file(
    root_path: Path,
    kind_dir: Path,
    kind: str,
    name: str,
    ws: Any,
) -> Path | None:
    """Locate the on-disk file for ``(kind, name)``.

    Search order:
      1. ``<kind_dir>/<name>.py`` (or ``.yaml``/``.yml`` for sub-agents)
      2. ``kohaku.yaml`` manifest entry whose ``name`` matches and whose
         ``module:`` dotted path resolves inside the workspace root.
    """
    candidate = kind_dir / f"{name}.py"
    if candidate.exists():
        return candidate
    if kind == "subagents":
        for ext in (".yaml", ".yml"):
            c = kind_dir / f"{name}{ext}"
            if c.exists():
                return c

    manifest = load_workspace_manifest(ws)
    key = MANIFEST_KEYS.get(kind)
    if key is None:
        return None
    for entry in manifest.get(key) or []:
        if not isinstance(entry, dict):
            continue
        if entry.get("name") != name:
            continue
        if kind in ("inputs", "outputs"):
            want = "input" if kind == "inputs" else "output"
            if classify_io(entry) != want:
                continue
        resolved = resolve_manifest_path(root_path, entry.get("module"))
        if resolved is not None:
            return resolved
    return None


def modules_summary(
    ws: Any,
    kind: str,
    workspace_files: list[dict],
) -> list[dict]:
    """Merge workspace files, manifest records, and package modules.

    Workspace-owned records are marked editable before ordered deduplication.
    """
    merged: list[dict] = []
    declared = workspace_manifest_entries(ws, kind)
    words = {
        one["name"]: {key: one[key] for key in ("description", "description_i18n")}
        for one in declared
        if one["description"]
    }
    for item in workspace_files:
        said = words.get(item["name"], {})
        merged.append({**item, **said, "source": "workspace", "editable": True})

    root_path = getattr(ws, "root_path", None)
    for entry in declared:
        path = (
            resolve_manifest_path(root_path, entry.get("module")) if root_path else None
        )
        if path is not None:
            entry = {
                **entry,
                "editable": True,
                "path": str(path.relative_to(root_path)).replace("\\", "/"),
            }
        merged.append(entry)

    merged.extend(package_entries(kind))
    return dedupe_preserve_order(merged)


def detect_class_name(py_path: Path, kind: str) -> str | None:
    """The class of a module file, when the module shape supports one.

    Sub-agents expose ``SubAgentConfig`` instances, so their manifest entries omit
    ``class`` and rely on loader attribute discovery.
    """
    if kind == "subagents":
        return None
    try:
        return class_of_module(read_all(py_path, encoding="utf-8"), kind)
    except (OSError, UnicodeDecodeError):
        return None
