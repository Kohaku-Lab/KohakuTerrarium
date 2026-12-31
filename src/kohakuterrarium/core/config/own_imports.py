"""Imports of the files that a creature brings along.

A file of a creature may import by name what lies beside it. Each folder is a package of
its own for that, ``kohaku_custom_<mark>``: ``import helper`` in one of its files gives
``kohaku_custom_<mark>.helper``, now and whenever the file asks later. Two folders never
share a helper, and all who load from one folder share its helpers, until one changed.
"""

import builtins
import hashlib
import importlib
import importlib.util
import os
import sys
import threading
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from importlib.machinery import (
    BYTECODE_SUFFIXES,
    EXTENSION_SUFFIXES,
    SOURCE_SUFFIXES,
    ExtensionFileLoader,
    FileFinder,
    ModuleSpec,
    PathFinder,
    SourceFileLoader,
    SourcelessFileLoader,
)
from pathlib import Path
from types import ModuleType
from typing import Any

# How the modules are called that are made of files.
FROM_A_FILE = "kohaku_custom_"
# Files in a creature's folder of this name go before an installed library.
CUSTOM = "custom"

_KINDS = (
    (ExtensionFileLoader, EXTENSION_SUFFIXES),
    (SourceFileLoader, SOURCE_SUFFIXES),
    (SourcelessFileLoader, BYTECODE_SUFFIXES),
)
_lock = threading.RLock()
_loading = threading.local()


def _state_of(file: str) -> tuple[int, int] | None:
    try:
        found = os.stat(file)
    except OSError:
        return None
    return found.st_mtime_ns, found.st_size


def _same_file(one: str | None, other: str | None) -> bool:
    return bool(one and other) and Path(one).resolve() == Path(other).resolve()


def _find(name: str, folders: Sequence[str]) -> ModuleSpec | None:
    """The module ``name`` that lies in one of ``folders``, as the disk is now."""
    open_folder = None
    for folder in folders:
        spec = FileFinder(folder, *_KINDS).find_spec(name)
        if spec is not None and spec.loader is not None:
            return spec
        open_folder = open_folder or spec
    return open_folder


class OwnFolder:
    """The modules in one folder; ``around`` is where they look for what is not there."""

    def __init__(self, name: str, path: str, around: "OwnFolder | None") -> None:
        self.name = name
        self.path = path
        self.around = around
        # Each loaded file and what it was like then, by the name of its module.
        self.loaded: dict[str, tuple[str, tuple[int, int] | None]] = {}
        package = ModuleType(name)
        package.__path__ = [path]
        package.__spec__ = ModuleSpec(name, None, is_package=True)
        package.__spec__.submodule_search_locations = package.__path__
        sys.modules[name] = package
        _folders[name] = self

    @property
    def is_current(self) -> bool:
        """Whether its loaded modules are still what the files say."""
        return self.name in sys.modules and all(
            name in sys.modules and _state_of(file) == state
            for name, (file, state) in list(self.loaded.items())
        )

    def holder_of(self, name: str, importer: str) -> "OwnFolder | None":
        """The folder whose module the file ``importer`` means by the top-level
        ``name``; None for one of Python, of a library or of the running program."""
        folders = [one for one in (self, self.around) if one is not None]
        for folder in folders:
            known = sys.modules.get(f"{folder.name}.{name}")
            if known is not None and (
                hasattr(known, "__path__") or getattr(known, "__file__", "") != importer
            ):
                return folder
        if name in sys.stdlib_module_names and name in sys.modules:
            return None
        for folder in folders:
            spec = _find(name, (folder.path,))
            if spec is None or not folder._goes_first(name, spec):
                continue
            is_package = spec.submodule_search_locations is not None
            if not is_package and _same_file(spec.origin, importer):
                # ``discord.py`` that imports discord means the library.
                continue
            return folder
        return None

    def _goes_first(self, name: str, spec: ModuleSpec) -> bool:
        """Whether the module ``spec`` goes before what else has that ``name``."""
        is_custom = Path(self.path).name == CUSTOM
        by_text = name in getattr(_loading, "now", ((), ()))[1]
        loaded = None if by_text else sys.modules.get(name)
        if name in sys.stdlib_module_names:
            return is_custom and loaded is None
        if spec.loader is None:
            return loaded is None and PathFinder.find_spec(name) is None
        if loaded is not None:
            known = getattr(loaded, "__file__", None)
        else:
            known = getattr(PathFinder.find_spec(name), "origin", None)
        if _same_file(known, spec.origin):
            return False
        installed = [one for one in sys.path if one.endswith("-packages")]
        return is_custom or PathFinder.find_spec(name, installed) is None


_folders: dict[str, OwnFolder] = {}
_newest: dict[tuple[str, str], OwnFolder] = {}


def _folder_at(path: Path, around: OwnFolder | None = None) -> OwnFolder:
    key = (str(path), around.path if around else "")
    known = _newest.get(key)
    if known is not None and known.around is around and known.is_current:
        return known
    mark = hashlib.sha256("\0".join(key).encode()).hexdigest()[:12]
    name, number = f"{FROM_A_FILE}{mark}", 1
    while name in _folders:
        number += 1
        name = f"{FROM_A_FILE}{mark}_{number}"
    _newest[key] = OwnFolder(name, str(path), around)
    return _newest[key]


def own_folder(file: Path, agent_path: Path | None) -> tuple[OwnFolder, ...]:
    """Where a ``file`` of the creature in ``agent_path`` finds its helpers: beside it,
    then in the creature's ``custom`` folder."""
    with _lock:
        beside = file.parent
        custom = (agent_path / CUSTOM).resolve() if agent_path is not None else None
        if custom is None or custom == beside or not custom.is_dir():
            return (_folder_at(beside),)
        shared = _folder_at(custom)
        if beside.is_relative_to(agent_path.resolve()):
            return _folder_at(beside, shared), shared
        return _folder_at(beside), shared


class _Imports:
    """``__import__`` for the files that find their helpers in ``folders``."""

    def __init__(self, folders: Sequence[OwnFolder]) -> None:
        self._folders = folders

    def __call__(
        self,
        name: str,
        globals: Mapping[str, Any] | None = None,
        locals: Mapping[str, Any] | None = None,
        fromlist: Sequence[str] | None = (),
        level: int = 0,
    ) -> ModuleType:
        about = globals or {}
        if level:
            if not about.get("__package__"):
                # The file itself is no part of a package, its folder is one.
                globals = {"__package__": self._folders[0].name}
            return builtins.__import__(name, globals, locals, fromlist, level)
        top = name.partition(".")[0]
        importer = str(about.get("__file__") or "")
        found = (one.holder_of(top, importer) for one in self._folders)
        if (folder := next(filter(None, found), None)) is None:
            return builtins.__import__(name, globals, locals, fromlist, level)
        whole = f"{folder.name}.{name}"
        try:
            if fromlist:
                return builtins.__import__(whole, globals, locals, fromlist)
            importlib.import_module(whole)
            return sys.modules[f"{folder.name}.{top}"]
        except ModuleNotFoundError as error:
            missing = error.name or ""
            if not missing.startswith(f"{folder.name}."):
                raise
            missing = missing.removeprefix(f"{folder.name}.")
            said = f"No module named {missing!r}"
            raise ModuleNotFoundError(said, name=missing) from None


def _names_for(folders: Sequence[OwnFolder]) -> dict[str, Any]:
    """The built-in names of a file that finds its helpers in ``folders``."""
    return {**vars(builtins), "__import__": _Imports(folders)}


class _OwnFile(SourceFileLoader):
    """Runs a file whose imports find what is beside it."""

    def __init__(self, name: str, file: str, folders: Sequence[OwnFolder]) -> None:
        super().__init__(name, file)
        self._folders = folders

    def exec_module(self, module: ModuleType) -> None:
        vars(module)["__builtins__"] = _names_for(self._folders)
        state = _state_of(self.path)
        super().exec_module(module)
        own = self._folders[0]
        if self.name.startswith(f"{own.name}."):
            own.loaded[self.name] = (self.path, state)


def _own_spec(name: str, found: ModuleSpec, folders: Sequence[OwnFolder]) -> ModuleSpec:
    """The module ``found`` on the disk under its whole ``name``."""
    if found.loader is None:
        spec = ModuleSpec(name, None, is_package=True)
        spec.submodule_search_locations = list(found.submodule_search_locations or ())
        return spec
    match found.loader:
        case SourceFileLoader():
            loader = _OwnFile(name, found.origin, folders)
        case ExtensionFileLoader():
            loader = ExtensionFileLoader(name, found.origin)
        case _:
            loader = SourcelessFileLoader(name, found.origin)
    return importlib.util.spec_from_file_location(
        name,
        found.origin,
        loader=loader,
        submodule_search_locations=found.submodule_search_locations,
    )


class _OwnModules:
    """Finds the modules below the packages that stand for folders."""

    @staticmethod
    def find_spec(
        name: str, path: Sequence[str] | None = None, target: Any = None
    ) -> ModuleSpec | None:
        folder = _folders.get(name.partition(".")[0])
        if folder is None or path is None:
            return None
        found = _find(name.rpartition(".")[2], list(path))
        return _own_spec(name, found, (folder,)) if found is not None else None


class _WhileLoading:
    """Finds what a file imports by a text, as with ``importlib.import_module``, while
    it is loaded."""

    @staticmethod
    def find_spec(
        name: str, path: Sequence[str] | None = None, target: Any = None
    ) -> ModuleSpec | None:
        folders, names = getattr(_loading, "now", ((), []))
        if path is not None or not folders:
            return None
        found = _find(name, [folder.path for folder in folders])
        if found is None:
            return None
        names.append(name)
        return _own_spec(name, found, folders)


@contextmanager
def _finding_by_text(folders: Sequence[OwnFolder]) -> Iterator[None]:
    """Let :class:`_WhileLoading` look into ``folders``; nothing it found stays known
    under its short name."""
    before = getattr(_loading, "now", ((), []))
    names: list[str] = []
    _loading.now = (folders, names)
    try:
        yield
    finally:
        _loading.now = before
        for known in list(sys.modules):
            if known.partition(".")[0] in names:
                sys.modules.pop(known, None)


def load_file(name: str, file: Path, agent_path: Path | None) -> ModuleType:
    """Run ``file`` as the module ``name`` for the creature in ``agent_path``."""
    folders = own_folder(file, agent_path)
    spec = importlib.util.spec_from_file_location(
        name, file, loader=_OwnFile(name, str(file), folders)
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    with _finding_by_text(folders):
        spec.loader.exec_module(module)
    return module


sys.meta_path.insert(0, _OwnModules)
sys.meta_path.append(_WhileLoading)

__all__ = ["CUSTOM", "FROM_A_FILE", "load_file"]
