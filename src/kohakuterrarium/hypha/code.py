"""The modules of KT that go to another place, as text."""

import json
import re
import sys
import zlib
from collections import deque
from functools import lru_cache
from typing import Any

from kohakuterrarium import __version__

# What travels. A package of the user is added when a tool of it says ``there``.
OURS = frozenset({"kohakuterrarium", "yaml", "aiofiles"})
BOOT = "kohakuterrarium.hypha.there.boot"
# What each line needs at once; the rest is asked for when it is imported.
FIRST = (
    "kohakuterrarium.hypha.there.hand",
    "kohakuterrarium.hypha.there.calls",
    "kohakuterrarium.hypha.there.files",
    "kohakuterrarium.builtins.tools.bash.bash",
    "kohakuterrarium.builtins.tools.python",
    "kohakuterrarium.builtins.tools.files.read",
    "kohakuterrarium.builtins.tools.files.write",
    "kohakuterrarium.builtins.tools.files.edit",
    "kohakuterrarium.builtins.tools.files.multi_edit",
    "kohakuterrarium.builtins.tools.files.glob",
    "kohakuterrarium.builtins.tools.files.grep",
    "kohakuterrarium.builtins.tools.files.tree",
)
# Packages whose ``__init__`` only makes things known to an engine or offers its modules.
_BARE = frozenset({"kohakuterrarium.studio", "kohakuterrarium.laboratory"})
_IMPORT = re.compile(
    r"^(?:from[ \t]+(?P<of>[\w.]+)[ \t]+import[ \t]+(?P<names>\([^)]*\)|[^\n]+)"
    r"|import[ \t]+(?P<plain>[^\n]+))",
    re.M,
)
_NAME = re.compile(r"\w+")

Sources = dict[str, tuple[bool, str]]


class NoSourceError(LookupError):
    """This KT has the module only as something that cannot be sent."""


def _spec(name: str) -> Any:
    """Where a module is, found without importing its packages: the other side names it."""
    known, folders, spec = "", None, None
    for part in name.split("."):
        known = f"{known}.{part}" if known else part
        if spec is not None and folders is None:
            return None
        finders = (getattr(one, "find_spec", None) for one in list(sys.meta_path))
        found = (find(known, folders, None) for find in finders if find is not None)
        try:
            spec = next((one for one in found if one is not None), None)
        except (ImportError, ValueError, AttributeError):
            return None
        if spec is None:
            return None
        folders = spec.submodule_search_locations
    return spec


@lru_cache(maxsize=4096)
def _module(name: str) -> tuple[bool, str] | None:
    """Whether ``name`` is a package, and its text; None for no such module."""
    if name in _BARE:
        return True, ""
    if name == __name__.partition(".")[0]:
        # The package itself, without its finder of former names and its exports.
        return True, f"__version__ = {__version__!r}\n"
    spec = _spec(name)
    if spec is None or spec.loader is None:
        # A folder of modules without an ``__init__`` is an empty package there.
        return (True, "") if spec is not None else None
    read = getattr(spec.loader, "get_source", None)
    text = read(name) if callable(read) else None
    if text is None:
        raise NoSourceError(f"KT has no text of its module {name} to send")
    return spec.submodule_search_locations is not None, text


def _is_package(name: str) -> bool:
    try:
        return (_module(name) or (False,))[0]
    except NoSourceError:
        return False


@lru_cache(maxsize=4096)
def _needs(name: str) -> tuple[str, ...]:
    """What a module imports at its top, by the text of it."""
    found = _module(name)
    if found is None:
        return ()
    package = name if found[0] else name.rpartition(".")[0]
    needs: list[str] = []
    for line in _IMPORT.finditer(found[1]):
        if line["plain"]:
            needs += [one.split()[0] for one in line["plain"].split(",") if one.strip()]
            continue
        source = line["of"]
        if source.startswith("."):
            ups = len(source) - len(source.lstrip("."))
            base = package.split(".")[: len(package.split(".")) - ups + 1]
            source = ".".join([*base, *filter(None, [source.lstrip(".")])])
        needs.append(source)
        if source.split(".")[0] in OURS and _is_package(source):
            names = _NAME.findall(line["names"].split("#")[0])
            needs += [f"{source}.{one}" for one in names]
    return tuple(dict.fromkeys(needs))


def sources(
    names: tuple[str, ...], sent: set[str], more: frozenset = frozenset()
) -> Sources:
    """The text of ``names`` and of all they import, without what was ``sent``.

    ``more`` are packages of the user that may travel too. Blocking.
    """
    found: Sources = {}
    waiting = deque(names)
    while waiting:
        name = waiting.popleft()
        if name in found or name in sent or name.split(".")[0] not in OURS | more:
            continue
        try:
            module = _module(name)
        except NoSourceError:
            # Compiled; who can do without it asks and hears that it is not there.
            if name in names:
                raise
            continue
        if module is None:
            continue
        found[name] = module
        if "." in name:
            waiting.append(name.rpartition(".")[0])
        waiting.extend(_needs(name))
    sent.update(found)
    return found


def packed(found: Sources) -> bytes:
    """Modules as they go over a line."""
    return zlib.compress(json.dumps(found).encode("utf-8"), 9)


@lru_cache(maxsize=1)
def first() -> tuple[bytes, frozenset[str]]:
    """What each line gets at once, and which modules those are (blocking)."""
    sent: set[str] = set()
    return packed(sources(FIRST, sent)), frozenset(sent)


@lru_cache(maxsize=1)
def boot() -> bytes:
    """The code that takes the modules in (blocking)."""
    return _module(BOOT)[1].encode("utf-8")


__all__ = ["OURS", "NoSourceError", "boot", "first", "packed", "sources"]
