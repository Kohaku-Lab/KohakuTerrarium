"""Locate a Python interpreter that child processes can run.

``sys.executable`` is not always an interpreter. In the embedded desktop stub it
is the application executable, which cannot run ``-c`` or ``-m`` by itself. The
stub accepts a dedicated flag that turns it into one (see
``launcher/interpreter_mode.py``).

This module imports only the standard library and the launcher flag constants so
it is safe to import from any layer.
"""

import os
import sys
from pathlib import Path

from kohakuterrarium.launcher.interpreter_mode import FLAG as STUB_FLAG
from kohakuterrarium.launcher.interpreter_mode import STUB_ENV, own_code
from kohakuterrarium.launcher.runtimes import next_runtime

PYTHON_ENV = "KT_PYTHON"
# Runs the module that the first word names, as ``-m`` does.
_RUN_MODULE = (
    "import runpy\ndel sys.argv[0]\n"
    "runpy.run_module(sys.argv[0], run_name='__main__', alter_sys=True)"
)


def executable_is_stub() -> bool:
    """Return whether ``sys.executable`` is the embedded application stub."""
    if os.environ.get(STUB_ENV) == sys.executable:
        return True
    try:
        return any(Path(sys.executable).resolve().parent.glob("python3*._pth"))
    except OSError:
        return False


def is_briefcase_runtime() -> bool:
    """Return whether the process runs under the desktop launcher.

    True for the embedded stub and for a real interpreter started by the launcher
    handoff (``KT_LAUNCHER_EXEC=1``).
    """
    return os.environ.get("KT_LAUNCHER_EXEC") == "1" or executable_is_stub()


def python_command() -> list[str]:
    """Return the argv prefix that runs a Python interpreter.

    ``KT_PYTHON`` wins so a shell that bundles an interpreter can name it. The
    embedded stub is addressed through its interpreter flag.
    """
    override = os.environ.get(PYTHON_ENV)
    if override:
        return [override]
    if executable_is_stub():
        return [sys.executable, STUB_FLAG]
    return [sys.executable]


def own_module(module: str, *words: str) -> list[str]:
    """What follows the name of a Python for it to run ``module`` as a program with ``words``.

    The folder where it starts is none of its places for modules. Only this is for KT's own
    programs: what a creature or the user runs finds the files beside it.
    """
    # The stub of an older app knows no ``-P``, and neither does Python 3.10.
    if sys.version_info < (3, 11) or executable_is_stub():
        return own_code(_RUN_MODULE, module, *words)
    return ["-P", "-m", module, *words]


def bundled_runtime() -> tuple[str, str] | None:
    """The interpreter and launcher directory that came with this KT, if any, for what
    starts it anew: those of the version that an update put here meanwhile."""
    python = os.environ.get(PYTHON_ENV)
    bootstrap = os.environ.get("KT_BOOTSTRAP_DIR")
    return next_runtime(python, bootstrap) if python and bootstrap else None


def drop_verbatim_prefix(path: str) -> str:
    """``\\\\?\\C:\\x`` as ``C:\\x``: cmd.exe cannot run or search a verbatim path."""
    if path.startswith("\\\\?\\UNC\\"):
        return "\\\\" + path[8:]
    if path.startswith("\\\\?\\"):
        return path[4:]
    return path
