"""Public API for building and running agent systems with KohakuTerrarium."""

import sys


def _with_own_modules_only() -> None:
    """Leave the folder where ``python -m kohakuterrarium…`` was typed out of the places for
    modules, where Python puts it first."""
    if getattr(sys.flags, "safe_path", False) or sys.flags.isolated:
        return
    # Python looks for the module now: the words after it are known already, its name is not.
    if sys.argv[:1] == ["-m"]:
        named = "".join(getattr(sys, "orig_argv", [])[-len(sys.argv) :][:1])
        if named.removeprefix("-m").partition(".")[0] == __name__:
            del sys.path[0]


_with_own_modules_only()

import functools
import importlib
import os
import platform
import warnings
from importlib.machinery import PathFinder

try:
    import winreg
except ImportError:
    winreg = None


def _processor_of_windows() -> str:
    """The processor of this computer, also for a Python made for another one."""
    place = r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"
    name = "PROCESSOR_ARCHITECTURE"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, place) as key:
            return str(winreg.QueryValueEx(key, name)[0])
    except OSError:
        return os.environ.get("PROCESSOR_ARCHITEW6432") or os.environ.get(name, "")


def _no_wmi(*_: str) -> None:
    raise OSError("not supported")


def _ask_windows_without_wmi() -> None:
    """Have ``platform`` tell the computer by what Windows says at once.

    Its query to WMI gives up after a second and leaves a thread behind, which on a busy
    computer ends the whole process. Without WMI it would start a shell for the version.
    """
    if getattr(platform, "_wmi", None) is None:
        return
    platform._wmi_query = _no_wmi
    platform._get_machine_win32 = _processor_of_windows
    version = ".".join(str(part) for part in sys.getwindowsversion()[:3])
    platform._syscmd_ver = lambda *_: ("Microsoft Windows", "", version)


_ask_windows_without_wmi()


def _canonical_path(path: str) -> str:
    return os.path.normcase(os.path.realpath(path))


def _adopt_own_launcher() -> None:
    """Replace a launcher package loaded from another tree with this tree's own.

    A desktop shell hands off to a release tree while keeping its bundled
    ``kohakuterrarium.launcher`` modules loaded. This drops them so launcher
    imports resolve inside this tree, exports the shell's bundled-release
    directory as ``KT_BUNDLED_RELEASE_DIR`` unless that is already set, and
    activates the libraries of this tree, of which an older shell leaves some out.
    """
    loaded = sys.modules.get("kohakuterrarium.launcher")
    if loaded is None:
        return
    own = _canonical_path(os.path.join(os.path.dirname(__file__), "launcher"))
    if any(_canonical_path(path) == own for path in getattr(loaded, "__path__", ())):
        return
    shell_paths = sys.modules.get("kohakuterrarium.launcher.paths")
    locate = getattr(shell_paths, "bundled_release_dir", None)
    if not os.environ.get("KT_BUNDLED_RELEASE_DIR") and callable(locate):
        bundle = locate()
        if bundle is not None:
            os.environ["KT_BUNDLED_RELEASE_DIR"] = str(bundle)
    for name in list(sys.modules):
        if name == "kohakuterrarium.launcher" or name.startswith(
            "kohakuterrarium.launcher."
        ):
            del sys.modules[name]
    interpreter_mode = importlib.import_module(
        "kohakuterrarium.launcher.interpreter_mode"
    )
    interpreter_mode.activate_libraries(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    )


_adopt_own_launcher()


class _FormerPlaces:
    """Finds the parts of KohakuTerrarium, those included that are somewhere else now.

    It is asked before the finder of Python, which takes a folder without code, such as
    git leaves behind for its ``__pycache__``, for a package.
    """

    @staticmethod
    def find_spec(name: str, path: object = None, target: object = None):
        if not name.startswith(f"{__name__}."):
            return None
        found = PathFinder.find_spec(name, path, target)
        former = f"{__name__}.utils.former"
        if (found is not None and found.origin) or name.startswith(former):
            return found
        return importlib.import_module(former).find_spec(name)


def _place_of_paths() -> int:
    """Where the finder of folders stands; an app may have put its own kind there."""
    for place, finder in enumerate(sys.meta_path):
        if isinstance(finder, type) and issubclass(finder, PathFinder):
            return place
    return len(sys.meta_path)


sys.meta_path.insert(_place_of_paths(), _FormerPlaces)

_EXPORTS = {
    "Activity": "kohakuterrarium.core.turn",
    "Agent": "kohakuterrarium.core.agent",
    "ConnectionResult": "kohakuterrarium.terrarium",
    "ContextSnapshot": "kohakuterrarium.core.conversation.context_snapshot",
    "Creature": "kohakuterrarium.terrarium",
    "DisconnectionResult": "kohakuterrarium.terrarium",
    "EngineEvent": "kohakuterrarium.terrarium",
    "EventFilter": "kohakuterrarium.terrarium",
    "EventKind": "kohakuterrarium.terrarium",
    "FunctionTool": "kohakuterrarium.modules.tool.function",
    "SessionReader": "kohakuterrarium.session.readonly.reader",
    "SessionStore": "kohakuterrarium.session.store",
    "Studio": "kohakuterrarium.studio",
    "Terrarium": "kohakuterrarium.terrarium",
    "TextChunk": "kohakuterrarium.core.turn",
    "TurnEnded": "kohakuterrarium.core.turn",
    "TurnResult": "kohakuterrarium.core.turn",
    "errors": "kohakuterrarium.errors",
    "tool": "kohakuterrarium.modules.tool.function",
    "validate": "kohakuterrarium.validate",
}

__version__ = "3.0.10"

__all__ = [
    "Activity",
    "Agent",
    "ConnectionResult",
    "ContextSnapshot",
    "FunctionTool",
    "Creature",
    "DisconnectionResult",
    "EngineEvent",
    "EventFilter",
    "EventKind",
    "SessionReader",
    "SessionStore",
    "Studio",
    "Terrarium",
    "TextChunk",
    "TurnEnded",
    "TurnResult",
    "errors",
    "tool",
    "validate",
    "__version__",
]


@functools.cache
def _warn_of_old_libraries() -> None:
    """Warn whoever uses a checkout that asks for newer libraries than it has."""
    checkout = importlib.import_module("kohakuterrarium.utils.install.checkout")
    if checkout.asks_anew():
        trouble = importlib.import_module("kohakuterrarium.utils.install.trouble")
        if lines := trouble.outdated_lines():
            warnings.warn("\n".join(lines), RuntimeWarning, stacklevel=3)


def __getattr__(name: str):
    module_path = _EXPORTS.get(name)
    if module_path is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    _warn_of_old_libraries()
    try:
        if module_path.startswith("kohakuterrarium.terrarium"):
            hooks = importlib.import_module("kohakuterrarium.studio.hooks")
            hooks.register_group_hooks()
        module = importlib.import_module(module_path)
        value = module if name in {"errors", "validate"} else getattr(module, name)
    except Exception as error:
        trouble = importlib.import_module("kohakuterrarium.utils.install.trouble")
        if not (said := trouble.explained_text(error)):
            raise
        errors = importlib.import_module("kohakuterrarium.errors")
        raise errors.InstallNotWholeError(said) from error
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(_EXPORTS))
