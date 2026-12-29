"""One part of a creature as its files have it: the entry, its code and who uses it.

Everything here requires blocking.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.packages.resolve import declared_by, package_for_module
from kohakuterrarium.studio.editors import wiring
from kohakuterrarium.studio.editors.modules_crud import read_module
from kohakuterrarium.studio.editors.workspace.fs import LocalWorkspace
from kohakuterrarium.studio.editors.workspace.manifest import (
    read_sidecar_schema,
    resolve_manifest_path,
)
from kohakuterrarium.studio.editors.workspace.wiring import (
    creature_configs,
    module_target,
)
from kohakuterrarium.studio.editors.yaml.creature import load_creature_file
from kohakuterrarium.utils.file.atomic import read_all

# What the page calls a part, and the list of the config with its entry.
KINDS = {
    "tool": "tools",
    "subagent": "subagents",
    "plugin": "plugins",
    "skill": "skills",
}


@dataclass(frozen=True)
class Code:
    """A file of a part that lies in the creature or in its workspace."""

    path: Path
    # Whether it is in the folder of the creature.
    own: bool
    # Its path there, or in the workspace.
    name: str
    class_name: str = ""

    def text(self) -> str:
        return read_all(self.path, encoding="utf-8")


@dataclass(frozen=True)
class Part:
    """A part of the creature in ``folder``; ``entry`` is None when the config has none."""

    kind: str
    name: str
    folder: Path
    workspace: Path
    config: AgentConfig
    entry: Any = None
    code: Code | None = None
    package: str = ""

    @property
    def lists(self) -> str:
        return KINDS[self.kind]

    def module(self) -> dict[str, Any] | None:
        """Its code as the editor of modules reads it."""
        if self.code is None or self.kind == "skill":
            return None
        schema = read_sidecar_schema(self.code.path) if self.kind == "plugin" else None
        return read_module(self.lists, self.code.text(), schema, self.code.class_name)


def find_part(
    kind: str, name: str, config: AgentConfig, folder: Path, workspace: str
) -> Part:
    """What the files say of the part ``name``."""
    listed = getattr(config, KINDS[kind]) if kind != "skill" else []
    entry = next((one for one in listed if _said(one, "name") == name), None)
    root, package = Path(workspace), ""
    module, class_name = _said(entry, "module"), _said(entry, "class_name", "class")
    builtin = _said(entry, "type") in ("builtin", "trigger")
    if entry is not None and not module and not builtin:
        package, declared = declared_by(KINDS[kind], name) or ("", {})
        module = str(declared.get("module") or "")
        class_name = str(declared.get("class") or declared.get("class_name") or "")
    code = _code(module, class_name, folder, root)
    if module and code is None and not package:
        dotted = module.removeprefix("@").replace("/", ".")
        package = package_for_module(dotted) or ""
    return Part(kind, name, folder, root, config, entry, code, package)


def _said(entry: Any, *keys: str) -> str:
    """The first of ``keys`` that an entry, a mapping or an object, has a text for."""
    read = entry.get if isinstance(entry, dict) else lambda key: getattr(entry, key, "")
    return next((str(found) for key in keys if (found := read(key))), "")


def _code(module: str, class_name: str, folder: Path, root: Path) -> Code | None:
    for path in (
        wiring.module_path(module, folder),
        resolve_manifest_path(root, module),
    ):
        if path is not None and path.suffix == ".py" and path.is_file():
            return code_at(path, folder, root, class_name)
    return None


def code_at(path: Path, folder: Path, root: Path, class_name: str = "") -> Code | None:
    """The file ``path`` when it lies in the creature or in the workspace."""
    path = path.resolve()
    for home, own in ((folder.resolve(), True), (root.resolve(), False)):
        if path.is_relative_to(home):
            return Code(path, own, path.relative_to(home).as_posix(), class_name)
    return None


def users_of(part: Part) -> list[str]:
    """The creatures of the workspace whose own config names the part."""
    workspace = LocalWorkspace.open(part.workspace)
    in_modules = part.code is not None and not part.code.own and part.kind != "skill"
    target = (
        module_target(workspace, part.lists, part.code.path) if in_modules else None
    )
    found = []
    for folder, file in creature_configs(workspace):
        try:
            config = load_creature_file(file)
        except (OSError, ValueError):
            continue
        if folder.resolve() == part.folder.resolve():
            found.append(folder.name)
        elif target is not None:
            if wiring.uses(config, part.lists, target, folder):
                found.append(folder.name)
        elif part.code is None and _names(config, part):
            found.append(folder.name)
    return found


def _names(config: dict[str, Any], part: Part) -> bool:
    """Whether a config names a part that is in no file of the workspace."""
    listed = config.get(part.lists)
    for one in listed if isinstance(listed, list) else []:
        name = one if isinstance(one, str) else _said(one, "name")
        module = "" if isinstance(one, str) else _said(one, "module")
        if name == part.name and not module.startswith("."):
            return True
    return False


__all__ = ["KINDS", "Code", "Part", "code_at", "find_part", "users_of"]
