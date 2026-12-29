"""A package of its own out of parts of a workspace.

It takes the chosen creatures, terrariums and modules, and what of the workspace they
use. The files keep their places; references to the workspace become ``@<package>/…``,
so the package works on every computer it is installed on.
"""

import ast
import re
import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from kohakuterrarium.packages.locations import (
    checked_new_name,
    get_package_root,
    is_entry,
    shown_name,
)
from kohakuterrarium.packages.resolve import declared_by
from kohakuterrarium.studio.catalog.catalog_sources import (
    MANIFEST_KEYS,
    load_workspace_manifest,
)
from kohakuterrarium.studio.editors.utils_paths import ensure_in_root
from kohakuterrarium.studio.editors.workspace.manifest import resolve_manifest_path
from kohakuterrarium.studio.editors.yaml.manifest import (
    append_entry,
    ensure_list,
    load_manifest,
    save_manifest,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.atomic import read_all

comes_from = deferred("kohakuterrarium.packages.installed.record:comes_from")
install_package_op = deferred(
    "kohakuterrarium.studio.catalog.packages.packages:install_package_op"
)

_YAML = (".yaml", ".yml")
_TEXT = (".md", ".txt", ".py", ".json")
_LISTS = tuple(dict.fromkeys(MANIFEST_KEYS.values()))
# What lies in a workspace and is not a part of it by itself.
_NO_PART = ("creatures", "terrariums", "modules", "kohaku.yaml", "kohaku.yml")
# A longer text in a config is prose and names no file.
_MAX_REF_CHARS = 400

_README = """# {name}

Install it: `kt install <this folder, or its git address>`
{start}{needs}"""


def _slots(node: Any) -> Iterator[tuple[Any, Any, str]]:
    """Every text in a loaded config, as its container, its place there and itself."""
    if isinstance(node, dict):
        pairs = list(node.items())
    elif isinstance(node, list):
        pairs = list(enumerate(node))
    else:
        return
    for place, value in pairs:
        if isinstance(value, str):
            yield node, place, value
        else:
            yield from _slots(value)


def _named(node: Any) -> Iterator[tuple[str, str]]:
    """The parts a config names without saying where they are, as list and name."""
    if isinstance(node, list):
        for one in node:
            yield from _named(one)
    if not isinstance(node, dict):
        return
    for key, value in node.items():
        for one in value if key in _LISTS and isinstance(value, list) else ():
            entry = one if isinstance(one, dict) else {"name": one}
            if entry.get("type") in ("builtin", "trigger") or entry.get("module"):
                continue
            if isinstance(entry.get("name"), str):
                yield key, entry["name"]
        yield from _named(value)


class _Taken:
    """What of the workspace goes into the package, found by following references."""

    def __init__(self, ws: Any) -> None:
        self.root: Path = ws.root_path.resolve()
        self.prefix: str | None = ws.ref_prefix()
        self.manifest = load_workspace_manifest(ws)
        self.files: set[Path] = set()
        self.entries: list[tuple[str, dict]] = []
        self.needs: set[str] = set()
        self._parts: set[Path] = set()

    def take(self, path: Path) -> None:
        """Take the part that ``path`` belongs to, and all it uses."""
        inside = path.relative_to(self.root).parts
        if len(inside) < 2 and (not inside or inside[0] in _NO_PART):
            return
        whole = inside[0] in ("creatures", "terrariums") and len(inside) > 1
        part = self.root.joinpath(*inside[:2]) if whole else path
        if part in self._parts:
            return
        self._parts.add(part)
        for file in self._files_of(part):
            if file not in self.files:
                self.files.add(file)
                self._follow(file)

    def _files_of(self, part: Path) -> list[Path]:
        """The files of a folder, or a file with those of its name beside it."""
        if part.is_file():
            beside = (f for f in part.parent.iterdir() if f.is_file())
            return [f for f in beside if f.name.startswith(f"{part.stem}.")]
        return [
            file
            for file in part.rglob("*")
            if file.is_file()
            and file.suffix != ".pyc"
            and not any(name.startswith(".") for name in file.relative_to(part).parts)
        ]

    def _follow(self, file: Path) -> None:
        if file.suffix in _YAML:
            config = _loaded(file)
            for _, _, text in _slots(config):
                self._follow_text(text, file.parent)
            for key, name in _named(config):
                self._follow_name(key, name)
        elif file.suffix == ".py":
            for used in _imported(file, self.root):
                self.take(used)
            for text in _texts_of(file):
                self._follow_text(text, None)

    def _follow_text(self, text: str, folder: Path | None) -> None:
        own = self.own_path(text, folder)
        if own is not None:
            self.take(own)
        elif len(text) <= _MAX_REF_CHARS and Path(text).is_absolute():
            if Path(text).is_file():
                self.needs.add(text)
        elif text.startswith("@") and "/" in text and "\n" not in text:
            package = text[1:].partition("/")[0]
            if get_package_root(package) is not None:
                self.needs.add(shown_name(package))

    def _follow_name(self, key: str, name: str) -> None:
        """Take a part that is named as one of a package: this one's, or another's."""
        for entry in self.manifest.get(key) or ():
            if isinstance(entry, dict) and entry.get("name") == name:
                file = resolve_manifest_path(self.root, entry.get("module"))
                if file is not None:
                    self.take(file)
                if (key, entry) not in self.entries:
                    self.entries.append((key, entry))
                return
        if found := declared_by(key, name):
            self.needs.add(shown_name(found[0]))

    def own_path(self, text: str, folder: Path | None) -> Path | None:
        """The file or folder of the workspace that ``text`` names, if it is one."""
        if not text or "\n" in text or len(text) > _MAX_REF_CHARS:
            return None
        if self.prefix is not None and text.startswith(f"{self.prefix}/"):
            candidates = [self.root / text[len(self.prefix) + 1 :]]
        elif text.startswith("@"):
            return None
        else:
            candidates = [Path(text)] if Path(text).is_absolute() else []
            if not candidates and folder is not None:
                candidates = [folder / text, self.root / text]
        for candidate in candidates:
            try:
                found = candidate.resolve()
                if found.exists() and found.is_relative_to(self.root):
                    return found
            except (OSError, ValueError):
                continue
        return None

    def rewritten(self, text: str, name: str) -> str:
        """``text`` with every reference to the workspace as one to the package."""
        if Path(text).is_absolute() and (own := self.own_path(text, None)):
            return f"@{name}/{own.relative_to(self.root).as_posix()}"
        if self.prefix is None:
            return text
        own_ref = rf"(?<![\w@./-]){re.escape(self.prefix)}/(?=\w)"
        return re.sub(own_ref, f"@{name}/", text)


def _loaded(file: Path) -> Any:
    """A YAML file as it can be written back; None when it cannot be read."""
    try:
        return load_manifest(file)
    except Exception:
        return None


def _tree(file: Path) -> ast.AST:
    try:
        return ast.parse(read_all(file, encoding="utf-8"))
    except (SyntaxError, ValueError):
        return ast.Module([], [])


def _texts_of(file: Path) -> list[str]:
    nodes = ast.walk(_tree(file))
    constants = (node.value for node in nodes if isinstance(node, ast.Constant))
    return [value for value in constants if isinstance(value, str)]


def _imported(file: Path, root: Path) -> Iterator[Path]:
    """The files and folders of the workspace ``root`` that a module imports."""
    for node in ast.walk(_tree(file)):
        bases = [file.parent, root]
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                bases = list(file.parents[node.level - 1 : node.level])
            before = f"{node.module}." if node.module else ""
            names = [before + alias.name for alias in node.names]
        else:
            continue
        for base in bases:
            if base.is_relative_to(root):
                for name in names:
                    yield from _found(base, name.split("."), root)


def _found(base: Path, parts: list[str], root: Path) -> Iterator[Path]:
    """What the import of ``parts`` below ``base`` loads: a package whole, or a file."""
    top = base / parts[0]
    if top.is_dir() and not (base == root and parts[0] in _NO_PART):
        yield top
        return
    for count in range(len(parts), 0, -1):
        module = base.joinpath(*parts[:count])
        if (code := module.with_name(f"{module.name}.py")).is_file():
            yield code
            return


def _sources_of(needs: set[str]) -> dict[str, str]:
    """What installs each package of ``needs`` on another computer, where that is known."""
    found = {name: comes_from(name) for name in sorted(needs)}
    return {name: source for name, source in found.items() if source}


def _write(taken: _Taken, root: Path, name: str, sources: dict[str, str]) -> None:
    """Write the files and the manifest of the package below ``root``."""
    for file in sorted(taken.files):
        target = root / file.relative_to(taken.root)
        target.parent.mkdir(parents=True, exist_ok=True)
        config = _loaded(file) if file.suffix in _YAML else None
        changed = False
        for place, key, text in _slots(config):
            if (new := taken.rewritten(text, name)) != text:
                place[key], changed = new, True
        if changed:
            save_manifest(target, config)
        elif file.suffix in _TEXT:
            source = read_all(file).decode("utf-8", errors="surrogateescape")
            new = taken.rewritten(source, name)
            target.write_bytes(new.encode("utf-8", errors="surrogateescape"))
        else:
            shutil.copyfile(file, target)

    manifest = root / "kohaku.yaml"
    doc = load_manifest(manifest)
    doc.update({"name": name, "version": "0.1.0"})
    if libraries := taken.manifest.get("python_dependencies"):
        doc["python_dependencies"] = libraries
    if sources:
        doc["packages"] = [
            source if source == f"@{other}" else {"name": other, "from": source}
            for other, source in sources.items()
        ]
    for key, entry in taken.entries:
        append_entry(ensure_list(doc, key), entry)
    save_manifest(manifest, doc)

    first = next(iter(sorted((root / "creatures").glob("*/config.y*ml"))), None)
    talk = f"kt ui @{name}/creatures/{first.parent.name}" if first else ""
    more = ", ".join(sorted(taken.needs - sources.keys()))
    about = _README.format(
        name=name,
        start=f"Start it: `{talk}`\n" if talk else "",
        needs=f"\nIt also needs: {more}\n" if more else "",
    )
    (root / "README.md").write_bytes(about.encode("utf-8"))


def make_package(ws: Any, name: str, folder: str | Path, parts: list[str]) -> dict:
    """Write the package ``name`` into ``folder`` and install it from there.

    ``parts`` are paths in the workspace: folders of creatures and terrariums, files of
    modules. Answers with the ``name``, the ``root`` it is in, the other packages it
    ``brings``, which are installed with it, and what else it ``needs``.

    Raises:
        ValueError: the name is none for a package, or a part lies outside.
        FileNotFoundError: a part is not there.
        FileExistsError: there is a package of that name, or its folder has files.
    """
    checked_new_name(name)
    if is_entry(name):
        raise FileExistsError(f"There is already a package '{name}' here")
    root = Path(folder).expanduser().resolve() / name
    if root.exists() and (not root.is_dir() or any(root.iterdir())):
        raise FileExistsError(f"{root} already exists and is not empty")
    taken = _Taken(ws)
    for part in parts:
        path = ensure_in_root(taken.root, part)
        if not path.exists():
            raise FileNotFoundError(part)
        taken.take(path)
    sources = _sources_of(taken.needs)
    root.mkdir(parents=True, exist_ok=True)
    try:
        _write(taken, root, name, sources)
        install_package_op(str(root), editable=True, deps="never")
    except BaseException:
        shutil.rmtree(root, ignore_errors=True)
        raise
    return {
        "name": name,
        "root": str(root),
        "brings": [*sources],
        "needs": sorted(taken.needs - sources.keys()),
    }
