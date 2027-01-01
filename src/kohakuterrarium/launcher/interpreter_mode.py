"""Run the embedded application stub as a ``python`` command line.

The Briefcase stub is not a Python interpreter: it cannot execute ``-c`` or
``-m`` on its own. Invoked as ``<stub> --kt-python ...`` it accepts the common
interpreter forms (``-c``, ``-m``, script path) and runs them against the active
release tree, so child processes can use the stub where they would otherwise use
``sys.executable``.
"""

import os
import runpy
import site
import sys
import traceback

from kohakuterrarium.launcher.paths import (
    package_deps_prefix,
    scheme_site_dirs,
    site_packages_dir,
    version_dir,
)
from kohakuterrarium.launcher.pointer import read_active_pointer

# The first lines of what KT runs with ``-c`` in a Python of its own: ``sys`` is part of
# Python and no file, and the folder where it starts has none of its modules.
OWN_MODULES = "import sys\nsys.path[:] = [one for one in sys.path if one]\n"

FLAG = "--kt-python"
STUB_ENV = "KT_STUB_EXECUTABLE"

_SWITCHES = frozenset({"-u", "-B", "-E", "-s", "-S", "-I", "-O", "-OO", "-q", "-b"})
_VALUED_SWITCHES = frozenset({"-X", "-W"})


def own_code(code: str, *words: str) -> list[str]:
    """What follows the name of any Python, 3.10 and the stub included, for it to run ``code``
    with ``words`` and with the modules of KT only.

    What ``PYTHONPATH`` names stays, and it works in the folder where it starts.
    """
    return ["-c", OWN_MODULES + code, *words]


def requested(argv: list[str]) -> bool:
    """Return whether ``argv`` asks for interpreter mode."""
    return len(argv) > 1 and argv[1] == FLAG


def activate_release(site_packages: str) -> None:
    """Redirect framework imports to a release tree, keeping launcher modules.

    Child processes find the same when ``PYTHONPATH`` already names the release: they
    read none of its ``.pth`` files.
    """
    if site_packages in sys.path:
        sys.path.remove(site_packages)
    sys.path.insert(0, site_packages)
    activate_libraries(site_packages)
    for name in list(sys.modules):
        if name == "kohakuterrarium" or (
            name.startswith("kohakuterrarium.")
            and not name.startswith("kohakuterrarium.launcher")
        ):
            del sys.modules[name]
    # The package that is forgotten may have put a finder of its own there, for its tree.
    sys.meta_path[:] = [
        finder
        for finder in sys.meta_path
        if getattr(finder, "__module__", "") != "kohakuterrarium"
    ]


def activate_libraries(release_site: str) -> None:
    """Make the libraries of a release importable here and in child processes.

    These are the folders its ``.pth`` files name, which rank right behind the release
    itself, and the installed package dependencies. Done again it changes nothing.
    """
    known = set(sys.path)
    site.addsitedir(release_site)
    named = [
        entry
        for entry in sys.path
        if entry not in known or _is_below(entry, release_site)
    ]
    sys.path[:] = _after_release(sys.path, named, release_site)
    _export(named, release_site)
    activate_package_deps(release_site)


def activate_package_deps(release_site: str) -> None:
    """Make installed package dependencies importable here and in child processes.

    They rank right after the release's own import paths, so a library the release
    ships always wins. Child processes are covered when ``PYTHONPATH`` already names
    the release, including for dependencies installed later.
    """
    deps_dirs = scheme_site_dirs(package_deps_prefix())
    active: list[str] = []
    for deps in deps_dirs:
        if not deps.is_dir():
            continue
        before = list(sys.path)
        site.addsitedir(str(deps))
        active += [str(deps), *(entry for entry in sys.path if entry not in before)]
    sys.path[:] = _after_release(sys.path, active, release_site)
    _export([str(deps) for deps in deps_dirs], release_site)


def _export(block: list[str], release_site: str) -> None:
    """Put ``block`` behind the release in ``PYTHONPATH``, if that names the release."""
    exported = os.environ.get("PYTHONPATH", "").split(os.pathsep)
    if any(_is_within(entry, release_site) for entry in exported):
        os.environ["PYTHONPATH"] = os.pathsep.join(
            _after_release(exported, block, release_site)
        )


def _is_within(entry: str, directory: str) -> bool:
    if not entry:
        return False
    path, parent = (
        os.path.normcase(os.path.realpath(item)) for item in (entry, directory)
    )
    return path == parent or path.startswith(parent + os.sep)


def _is_below(entry: str, directory: str) -> bool:
    return _is_within(entry, directory) and not _is_within(directory, entry)


def _after_release(paths: list[str], block: list[str], release_site: str) -> list[str]:
    """Return ``paths`` with ``block`` moved behind the last release entry, or the end."""
    block = list(dict.fromkeys(block))
    others = [entry for entry in paths if entry not in block]
    release = [i for i, entry in enumerate(others) if _is_within(entry, release_site)]
    position = release[-1] + 1 if release else len(others)
    return others[:position] + block + others[position:]


def _activate_active_release() -> None:
    pointer = read_active_pointer()
    if pointer is None:
        return
    site = site_packages_dir(version_dir(pointer.version))
    if site.is_dir():
        activate_release(str(site))


def _split(args: list[str]) -> tuple[str, str, list[str]] | None:
    """Return ``(kind, target, rest)`` for the first program argument."""
    index = 0
    while index < len(args):
        arg = args[index]
        if arg in _SWITCHES:
            index += 1
        elif arg in _VALUED_SWITCHES:
            index += 2
        elif arg == "-c":
            return (
                ("code", args[index + 1], args[index + 2 :])
                if index + 1 < len(args)
                else None
            )
        elif arg == "-m":
            return (
                ("module", args[index + 1], args[index + 2 :])
                if index + 1 < len(args)
                else None
            )
        elif arg == "-":
            return "stdin", "-", args[index + 1 :]
        else:
            return "script", arg, args[index + 1 :]
    return None


def _run_program(kind: str, target: str, rest: list[str]) -> None:
    if kind == "code":
        sys.argv = ["-c", *rest]
        exec(compile(target, "<string>", "exec"), {"__name__": "__main__"})
    elif kind == "module":
        sys.argv = [target, *rest]
        runpy.run_module(target, run_name="__main__", alter_sys=True)
    elif kind == "stdin":
        sys.argv = ["-", *rest]
        exec(compile(sys.stdin.read(), "<stdin>", "exec"), {"__name__": "__main__"})
    else:
        sys.argv = [target, *rest]
        runpy.run_path(target, run_name="__main__")


def run(argv: list[str]) -> int:
    """Run the program described by ``argv`` and return its exit status."""
    parsed = _split(argv[2:])
    if parsed is None:
        sys.stderr.write(f"usage: {FLAG} [-c code | -m module | script] [args...]\n")
        return 2
    os.environ["KT_LAUNCHER_EXEC"] = "1"
    sys.path.insert(0, "")
    _activate_active_release()
    try:
        _run_program(*parsed)
    except SystemExit as exc:
        code = exc.code
        if code is None:
            return 0
        if isinstance(code, int):
            return code
        sys.stderr.write(f"{code}\n")
        return 1
    except BaseException:
        traceback.print_exc()
        return 1
    return 0
