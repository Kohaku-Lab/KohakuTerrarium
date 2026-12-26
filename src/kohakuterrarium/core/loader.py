"""Loading of custom components from files and installed packages."""

import copy
import importlib
import importlib.util
import inspect
import re
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, TypeVar

from kohakuterrarium import __version__
from kohakuterrarium.packages.in_use import note_loading
from kohakuterrarium.packages.installed.at_fault import of_package, package_at_fault
from kohakuterrarium.packages.libraries.place import see_new_libraries
from kohakuterrarium.packages.locations import get_package_root
from kohakuterrarium.packages.resolve import (
    ensure_module_importable,
    package_for_module,
    resolve_package_path,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.limits import current_limits, runs_code
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.wording.config_values import (
    A_MAPPING,
    did_you_mean,
    wrong_kind,
)

name_now = deferred("kohakuterrarium.utils.former:name_now")

logger = get_logger(__name__)

T = TypeVar("T")


class ModuleLoadError(Exception):
    """Raised when a configured module or object cannot be loaded."""

    pass


@dataclass(frozen=True)
class Part:
    """What the ``class`` of a tool, a plugin or another ``kind`` has to be.

    ``base`` is the class it subclasses, or one of several. What has all ``methods``
    will do as well.
    """

    kind: str
    base: type | tuple[type, ...]
    methods: tuple[str, ...] = ()

    def fits(self, value: Any) -> bool:
        """Whether ``value``, a class or an object, is such a part."""
        cls = value if isinstance(value, type) else type(value)
        if issubclass(cls, self.base):
            return True
        return bool(self.methods) and all(
            callable(getattr(value, name, None)) for name in self.methods
        )

    def no_fit(self, name: str, place: object) -> ModuleLoadError:
        """The error for ``name`` in the file or module ``place``, which is no such part."""
        bases = self.base if isinstance(self.base, tuple) else (self.base,)
        wanted = " or ".join(base.__name__ for base in bases)
        or_function = (
            " or a function with `@kohakuterrarium.tool` above it"
            if self.kind == "tool"
            else ""
        )
        return ModuleLoadError(
            f"`{name}` in {place} is no {self.kind}; `class` names a class that "
            f"subclasses {wanted}{or_function}"
        )


def _as_taken(cls: Any, options: dict[str, Any]) -> dict[str, Any]:
    """The arguments for ``cls``: a class with a parameter ``options`` gets there
    every setting that is no parameter of its own."""
    try:
        taken = inspect.signature(cls).parameters
    except (TypeError, ValueError):
        return options
    place = taken.get("options")
    if place is None or place.kind is place.VAR_KEYWORD or "options" in options:
        return options
    named = {key: value for key, value in options.items() if key in taken}
    rest = {key: value for key, value in options.items() if key not in taken}
    return {**named, "options": rest} if rest else named


def _is_part(name: str | None, module_path: str) -> bool:
    """Whether ``name`` is the dotted ``module_path`` or a package it lies in."""
    return bool(name) and f"{module_path}.".startswith(f"{name}.")


def _written_as_file(module_path: str) -> str:
    """The dotted name for a ``module`` that is written as a path, or ``""``."""
    if "/" not in module_path and "\\" not in module_path:
        return ""
    parts = PurePosixPath(module_path.replace("\\", "/").removesuffix(".py")).parts
    return ".".join(part for part in parts if part not in (".", "..", "/"))


class OtherVersionError(ModuleLoadError):
    """Raised for code that imports a part of KohakuTerrarium which this one lacks."""


def _absent_part(error: BaseException) -> str:
    """The module of KohakuTerrarium, or the name in one, that ``error`` did not find."""
    module = getattr(error, "name", None) or ""
    if not isinstance(error, ImportError) or not module.startswith("kohakuterrarium."):
        return ""
    if isinstance(error, ModuleNotFoundError):
        return module
    name = re.match(r"cannot import name '(\w+)' from '", str(error))
    return f"{module}.{name[1]}" if name else ""


def _for_other_version(
    module_path: str, error: BaseException
) -> OtherVersionError | None:
    """The error for code of ``module_path`` that needs another KohakuTerrarium."""
    part = _absent_part(error)
    if not part:
        return None
    here = f"KohakuTerrarium {__version__}"
    if _is_part(part, module_path):
        return OtherVersionError(f"There is no Python module '{part}' in {here}")
    told = (
        f"{module_path}{of_package(package_at_fault(error))} is written for an older "
        f"KohakuTerrarium: it uses {part}, "
    )
    if now := name_now(part):
        return OtherVersionError(f"{told}which is {now} in {__version__}")
    return OtherVersionError(f"{told}which {__version__} does not have")


def _needs(module_path: str, error: ModuleNotFoundError) -> str:
    """The sentence about a library that the code of ``module_path`` imports."""
    return (
        f"{module_path} needs the Python module '{error.name}', which is not "
        "installed. Install its library; a package names it under "
        "`python_dependencies` in its kohaku.yaml"
    )


def _why_not_imported(module_path: str, error: ImportError) -> str:
    if not isinstance(error, ModuleNotFoundError):
        return f"Cannot import package '{module_path}': {error}"
    if not _is_part(error.name, module_path):
        return _needs(module_path, error)
    package = package_for_module(module_path)
    if package is None:
        return (
            f"Cannot import package '{module_path}'. Make sure it's installed: {error}"
        )
    root = get_package_root(package)
    return f"There is no Python module '{error.name}' in {root}"


def _classes_of(module: Any) -> list[str]:
    """The classes that a module defines itself, and its objects that run code: tools
    made of functions among them."""
    return [
        name
        for name, value in vars(module).items()
        if (isinstance(value, type) and value.__module__ == module.__name__)
        or getattr(type(value), "runs_code", None)
    ]


class OptionsError(ModuleLoadError):
    """Raised for options that a class needs and does not get, or does not take."""


class CodeLeftOutError(ModuleLoadError):
    """Raised for a part that a creature without commands does not get."""


def takes_option(cls: Any, name: str) -> bool:
    """Whether the constructor of ``cls`` has a place for the option ``name``."""
    try:
        params = inspect.signature(cls).parameters.values()
    except (TypeError, ValueError):
        return True
    return any(p.name == name or p.kind is p.VAR_KEYWORD for p in params)


def _misfit(cls: Any, options: dict[str, Any]) -> str:
    """Which options ``cls`` needs or does not take, or ``""``."""
    try:
        params = inspect.signature(cls).parameters.values()
    except (TypeError, ValueError):
        return ""
    by_name = (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY)
    missing = [
        f"`{p.name}`"
        for p in params
        if p.kind in by_name and p.default is p.empty and p.name not in options
    ]
    unknown = [f"`{name}`" for name in options if not takes_option(cls, name)]
    said = []
    if missing:
        said.append(f"needs the option {', '.join(missing)}")
    if unknown:
        said.append(f"does not take the option {', '.join(unknown)}")
    return f"{cls.__name__} {' and '.join(said)}" if said else ""


def _own_copy(made: T, options: Mapping[str, Any], given: dict[str, Any]) -> T:
    """A copy of an object that a module has ready, so that no two creatures share it."""
    if options:
        named = ", ".join(f"`{name}`" for name in options)
        raise ModuleLoadError(
            f"{named} is given to an object that already exists; only a class takes "
            "options"
        )
    try:
        own = copy.deepcopy(made)
    except Exception as e:
        raise ModuleLoadError(
            f"{type(made).__name__} cannot be copied for each creature; name the class "
            f"instead of an object: {e}"
        ) from e
    for name, value in given.items():
        if value is not None:
            setattr(own, name, value)
    return own


def make_instance(cls: type[T] | T, options: dict[str, Any], **given: Any) -> T:
    """``cls`` made with ``options``; ModuleLoadError names those that do not fit.

    An object that is no class, as ``@kohakuterrarium.tool`` makes one, is copied.
    ``given`` are arguments of KT itself: they go by name, never into ``options``.
    """
    if not isinstance(options, Mapping):
        raise ModuleLoadError(wrong_kind("options", options, A_MAPPING))
    if not callable(cls):
        return _own_copy(cls, options, given)
    arguments = {**given, **_as_taken(cls, options)}
    try:
        return cls(**arguments)
    except TypeError as e:
        if why := _misfit(cls, arguments):
            raise OptionsError(why) from e
        raise


class ModuleLoader:
    """Resolve configured classes and objects from agent files or packages.

    Under limits it loads nothing from files, and from installed packages only what
    is known to run no code.
    """

    def __init__(self, agent_path: Path | None = None):
        """Initialize with the base directory for relative custom modules."""
        self.agent_path = agent_path
        self._limited = current_limits() is not None
        self._loaded_modules: dict[str, Any] = {}
        self._module_counter = 0

    def load_class(
        self,
        module_path: str,
        class_name: str,
        module_type: str = "custom",
    ) -> type[T]:
        """Load a named class from a custom file or package module."""
        self._require_known(module_path, module_type)
        try:
            match module_type:
                case "custom":
                    return self._load_from_file(module_path, class_name)
                case "package":
                    cls = self._load_from_package(module_path, class_name)
                    if self._limited and not (
                        isinstance(cls, type) and not runs_code(cls)
                    ):
                        raise CodeLeftOutError(f"{class_name} may run code")
                    return cls
                case _:
                    raise ModuleLoadError(f"Unknown module type: {module_type}")
        except ModuleLoadError:
            raise
        except Exception as e:
            if other := _for_other_version(module_path, e):
                raise other from e
            if isinstance(e, ModuleNotFoundError):
                raise ModuleLoadError(_needs(module_path, e)) from e
            raise ModuleLoadError(
                f"Failed to load {class_name} from {module_path}: {e}"
            ) from e

    def load_instance(
        self,
        module_path: str,
        class_name: str,
        module_type: str = "custom",
        options: dict[str, Any] | None = None,
        part: Part | None = None,
    ) -> T:
        """Load a class and instantiate it with configured options.

        ModuleLoadError says so when the class, or what it makes, is no ``part``.
        """
        found = self.load_class(module_path, class_name, module_type)
        if part is None:
            return make_instance(found, options or {})
        no_fit = part.no_fit(
            class_name, self.module_file(module_path, module_type) or module_path
        )
        if not part.fits(found):
            # A function may make the part, unless it is what a tool is to be made of.
            if isinstance(found, type) or not callable(found):
                raise no_fit
            if inspect.iscoroutinefunction(found):
                raise no_fit
            if part.kind == "tool" and _misfit(found, options or {}):
                raise no_fit
        made = make_instance(found, options or {})
        if not part.fits(made):
            raise no_fit
        return made

    def load_config_object(
        self,
        module_path: str,
        object_name: str | None,
        module_type: str = "custom",
        *,
        kind: type | None = None,
        named: str = "",
    ) -> Any:
        """Load a named module-level configuration object.

        Without an ``object_name`` it is the only object of the type ``kind`` that the
        module has, or the one whose ``name`` is ``named``.
        """
        self._require_known(module_path, module_type)
        try:
            match module_type:
                case "custom":
                    module = self._load_module_from_file(module_path)
                case "package":
                    module = self._import_or_say_why(module_path)
                case _:
                    raise ModuleLoadError(f"Unknown module type: {module_type}")
            if object_name:
                if not hasattr(module, object_name):
                    raise ModuleLoadError(
                        f"Object '{object_name}' not found in module {module_path}"
                    )
                return getattr(module, object_name)

            found = {id(one): one for one in vars(module).values()}
            found = [one for one in found.values() if kind and isinstance(one, kind)]
            called = [one for one in found if getattr(one, "name", None) == named]
            if len(called) == 1 or len(found) == 1:
                return (called or found)[0]
            wanted = kind.__name__ if kind else "object"
            raise ModuleLoadError(
                f"{module_path} has no {wanted} named '{named}'; name the object in "
                "`config`"
            )

        except ModuleLoadError:
            raise
        except Exception as e:
            if other := _for_other_version(module_path, e):
                raise other from e
            raise ModuleLoadError(
                f"Failed to load {object_name or named} from {module_path}: {e}"
            ) from e

    def module_file(self, module_path: str, module_type: str = "custom") -> Path | None:
        """The file of a module that was loaded; ``None`` when it has none."""
        if module_type == "custom":
            module = self._load_module_from_file(module_path)
        else:
            module = sys.modules.get(module_path)
        file = getattr(module, "__file__", None)
        return Path(file) if file else None

    def _require_known(self, module_path: str, module_type: str) -> None:
        """Under limits, refuse a module no administrator installed before it is run."""
        if not self._limited or module_type not in ("custom", "package"):
            return
        ours = module_path.split(".", 1)[0] == "kohakuterrarium"
        if module_type == "custom" or not (ours or package_for_module(module_path)):
            raise CodeLeftOutError(f"{module_path} may run code")

    def _load_from_file(self, rel_path: str, class_name: str) -> type:
        """Load class from Python file in agent folder."""
        module = self._load_module_from_file(rel_path)

        if not hasattr(module, class_name):
            raise ModuleLoadError(
                f"Class '{class_name}' not found in module {rel_path}"
                f"{did_you_mean(class_name, _classes_of(module))}"
            )

        cls = getattr(module, class_name)
        logger.debug(
            "Loaded class from file",
            class_name=class_name,
            path=rel_path,
        )
        return cls

    def _load_module_from_file(self, rel_path: str) -> Any:
        """Load module from Python file.

        ``rel_path`` may also be a ``@pkg/...`` package reference or an
        absolute path — both bypass the agent-folder join.
        """
        if rel_path.startswith("@"):
            full_path = resolve_package_path(rel_path)
        else:
            candidate = Path(rel_path).expanduser()
            if candidate.is_absolute():
                full_path = candidate.resolve()
            else:
                if self.agent_path is None:
                    raise ModuleLoadError(
                        "agent_path required for custom modules. "
                        "Set agent_path when creating ModuleLoader."
                    )
                full_path = (self.agent_path / candidate).resolve()

        if not full_path.exists():
            raise ModuleLoadError(f"Module file not found: {full_path}")

        if not full_path.suffix == ".py":
            raise ModuleLoadError(f"Module must be a Python file: {full_path}")

        cache_key = str(full_path)
        if cache_key in self._loaded_modules:
            return self._loaded_modules[cache_key]

        see_new_libraries()
        note_loading(full_path)
        # File-backed modules need unique names so identical stems do not collide.
        self._module_counter += 1
        module_name = f"kohaku_custom_{self._module_counter}_{full_path.stem}"

        # A module may import by name what lies beside it or in the agent's
        # ``custom`` folder.
        agent_custom_path = (
            str(self.agent_path / "custom") if self.agent_path is not None else None
        )
        own_folder = str(full_path.parent)
        folder_added = own_folder not in sys.path
        if folder_added:
            sys.path.append(own_folder)
        path_added = False
        if agent_custom_path is not None and agent_custom_path not in sys.path:
            sys.path.insert(0, agent_custom_path)
            path_added = True

        try:
            spec = importlib.util.spec_from_file_location(module_name, full_path)
            if spec is None or spec.loader is None:
                raise ModuleLoadError(f"Cannot create module spec for: {full_path}")

            module = importlib.util.module_from_spec(spec)
            sys.modules[module_name] = module
            spec.loader.exec_module(module)

            self._loaded_modules[cache_key] = module

            logger.debug("Loaded module from file", path=str(full_path))
            return module

        finally:
            if path_added and agent_custom_path in sys.path:
                sys.path.remove(agent_custom_path)
            if folder_added and own_folder in sys.path:
                sys.path.remove(own_folder)

    def _load_from_package(self, module_path: str, class_name: str) -> type:
        """Load class from installed package."""
        module = self._import_or_say_why(module_path)

        if not hasattr(module, class_name):
            raise ModuleLoadError(
                f"Class '{class_name}' not found in package {module_path}"
                f"{did_you_mean(class_name, _classes_of(module))}"
            )

        cls = getattr(module, class_name)
        logger.debug(
            "Loaded class from package",
            class_name=class_name,
            package=module_path,
        )
        return cls

    def _import_or_say_why(self, module_path: str) -> Any:
        """The dotted module; ModuleLoadError says why it cannot be imported."""
        if dotted := _written_as_file(module_path):
            raise ModuleLoadError(
                f"`module` in a package is a dotted name, not a file: write {dotted}"
            )
        try:
            return self._import_package_module(module_path)
        except ImportError as e:
            if other := _for_other_version(module_path, e):
                raise other from e
            raise ModuleLoadError(_why_not_imported(module_path, e)) from e

    @staticmethod
    def _import_package_module(module_path: str) -> Any:
        """Import a dotted module, retrying once after locating its installed package.

        A folder of the same name in the working directory does not hide the package.
        """
        see_new_libraries()
        try:
            return importlib.import_module(module_path)
        except ModuleNotFoundError as e:
            if not _is_part(e.name, module_path) or not ensure_module_importable(
                module_path
            ):
                raise
            top = module_path.split(".", 1)[0]
            if getattr(sys.modules.get(top), "__file__", None) is None:
                sys.modules.pop(top, None)
            importlib.invalidate_caches()
            return importlib.import_module(module_path)

    def clear_cache(self) -> None:
        """Clear loaded module cache."""
        self._loaded_modules.clear()


def load_custom_module(
    agent_path: Path,
    module_path: str,
    class_name: str,
    module_type: str = "custom",
    options: dict[str, Any] | None = None,
) -> Any:
    """Load and instantiate one custom component without retaining a loader."""
    loader = ModuleLoader(agent_path)
    return loader.load_instance(module_path, class_name, module_type, options)
