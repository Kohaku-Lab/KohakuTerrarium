"""Module CRUD primitives (scaffold / save / save_doc / delete).

Uses the per-kind code-generation dispatcher for scaffolding and structured
updates. ``LocalWorkspace`` resolves workspace-native or manifest-declared paths
before delegating here.
"""

import shutil
from pathlib import Path

from kohakuterrarium.studio.editors.codegen.contract import (
    RoundTripError,
    check_python,
)
from kohakuterrarium.studio.editors.codegen.init import get_codegen
from kohakuterrarium.studio.editors.codegen.module_class import class_of_module
from kohakuterrarium.studio.editors.starters import starter_form
from kohakuterrarium.studio.editors.utils_paths import sanitize_name
from kohakuterrarium.studio.editors.workspace.manifest import (
    read_sidecar_schema,
    save_sidecar_doc,
    write_codegen_sidecars,
)


def _singular(kind: str) -> str:
    return kind[:-1] if kind.endswith("s") else kind


def render_module(
    kind: str, name: str, template: str | None, description: str = ""
) -> str:
    """The source a new ``kind`` module named ``name`` gets from a starter.

    ``template`` is a starter id (see :mod:`..starters`); None is the default.
    ``description`` takes the place of the one the starter has.
    """
    form = starter_form(kind, template)
    form.update({"name": sanitize_name(name), "kind": _singular(kind)})
    if description:
        form["description"] = description
    return get_codegen(kind).render_new(form)


def scaffold_module(
    kind_dir: Path, kind: str, name: str, template: str | None, description: str = ""
) -> Path:
    """Scaffold a new Python module from a starter and return its path.

    Existing destinations raise ``FileExistsError``; an unknown starter raises
    ``UnknownStarterError`` (a ``ValueError``) before anything is written.
    """
    name = sanitize_name(name)
    path = kind_dir / f"{name}.py"
    if path.exists():
        raise FileExistsError(f"{kind}/{name}")
    source = render_module(kind, name, template, description)
    kind_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8")
    write_codegen_sidecars(get_codegen(kind), starter_form(kind, template), path)
    return path


def rendered_source(
    kind: str, name: str, data: dict, on_disk: str | None, declared: str = ""
) -> str:
    """The source a save of ``data`` writes; ``on_disk`` is what the file holds now.

    Raw mode is ``raw_source`` itself. Simple mode writes the form into
    ``raw_source`` when given, else into the file, else into a new module.
    ``declared`` is the class that a manifest names for the module.
    """
    mode, raw = data.get("mode", "simple"), data.get("raw_source") or ""
    if mode == "raw":
        if not raw:
            raise ValueError("raw_source required in raw mode")
        return raw
    if mode != "simple":
        raise ValueError(f"unknown mode: {mode!r}")
    form, body = data.get("form") or {}, data.get("execute_body")
    cg = get_codegen(kind)
    if raw or on_disk is not None:
        source = raw or on_disk or ""
        named = (declared, form.get("class_name")) if declared else ()
        class_name = class_of_module(source, kind, *named) or ""
        return cg.update_existing(source, form, body, class_name)
    identity = {"name": sanitize_name(name), "kind": _singular(kind)}
    return cg.render_new({**form, **identity, "execute_body": body})


def read_module(
    kind: str, source: str, options_schema: list | None, *named: str | None
) -> dict:
    """``source`` as the form shows it; ``options_schema`` is a plugin's sidecar.

    ``named`` are the classes to look for first, see ``class_of_module``.
    """
    cg = get_codegen(kind)
    class_name = class_of_module(source, kind, *named) or ""
    if kind == "plugins":
        return {
            **cg.parse_back(
                source, sidecar_schema=options_schema, class_name=class_name
            ),
            "raw_source": source,
        }
    return {**cg.parse_back(source, class_name=class_name), "raw_source": source}


def view_module(
    kind: str, name: str, data: dict, path: Path | None, declared: str = ""
) -> dict:
    """Unsaved ``data`` as source and as form, without writing a file.

    ``NotPythonError`` or ``RoundTripError`` say why the other view cannot show it.
    """
    on_disk = path.read_text(encoding="utf-8") if path is not None else None
    source = rendered_source(kind, name, data, on_disk, declared)
    check_python(source)
    form = data.get("form") or {}
    schema = form.get("options_schema")
    if schema is None and path is not None:
        schema = read_sidecar_schema(path)
    view = read_module(kind, source, schema, form.get("class_name"), declared)
    if view["mode"] == "raw" and data.get("mode") == "raw":
        raise RoundTripError(view["warnings"][-1]["message"])
    return view


def save_module(
    kind: str,
    name: str,
    data: dict,
    *,
    existing_path: Path | None,
    fallback_path: Path,
    declared: str = "",
) -> Path:
    """Persist a module in raw-source or structured form mode.

    Existing modules are updated in place; new modules use ``fallback_path``. What
    is written, and what is refused, is :func:`rendered_source`.
    """
    name = sanitize_name(name)
    path = existing_path or fallback_path
    on_disk = path.read_text(encoding="utf-8") if path.exists() else None
    source = rendered_source(kind, name, data, on_disk, declared)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8")
    write_codegen_sidecars(get_codegen(kind), data.get("form") or {}, path)
    return path


def save_module_doc(py_path: Path, content: str) -> None:
    """Write a module's Markdown documentation sidecar."""
    save_sidecar_doc(py_path, content)


def copy_module(path: Path, kind_dir: Path, name: str) -> None:
    """Copy the module file ``path`` in as ``name``, with what is kept beside it."""
    kind_dir.mkdir(parents=True, exist_ok=True)
    for file in path.parent.glob("*"):
        if file.is_file() and file.name.startswith(f"{path.stem}."):
            shutil.copyfile(file, kind_dir / f"{name}{file.name[len(path.stem):]}")


def delete_module(kind: str, name: str, path: Path | None) -> None:
    """Delete a module file, raising ``FileNotFoundError`` when absent."""
    sanitize_name(name)
    if path is None:
        raise FileNotFoundError(f"{kind}/{name}")
    path.unlink()
