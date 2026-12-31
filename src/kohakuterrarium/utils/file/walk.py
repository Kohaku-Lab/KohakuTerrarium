"""
Gitignore-aware file walking with early termination.

Provides directory/file iterators that respect ``.gitignore`` at every
level (scoped rules included, via
:class:kohakuterrarium.utils.file.ignore.GitIgnoreFilter) and skip
common build/cache directories immediately.  Used by the grep and glob
tools; the tree tool shares the skip/ignore/link helpers but walks with
its own recursive builder (per-directory sorting, depth limits and
truncation reporting).

Every walk ends: a real folder is entered once. One that several names
lead to is entered at its own place when that is part of the walk, else
through the first link; a link back to a folder it lies in is not entered.

Traversal is built on ``os.scandir``: one listing call per directory
supplies the name, directory/file type and — on Windows — the stat
data for every entry, so walking costs one syscall pass per directory
instead of one metadata query per entry.
"""

import fnmatch
import math
import os
import re
import stat
import threading
import time
from collections import deque
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from itertools import chain
from os import scandir
from pathlib import Path, PurePath
from typing import NamedTuple

from kohakuterrarium.utils.file.ignore import GitIgnoreFilter

# ── always-skip dirs ─────────────────────────────────────────────────
# Directories unconditionally skipped regardless of .gitignore state.
# Kept as a frozenset for O(1) exact-name lookups.

ALWAYS_SKIP_NAMES: frozenset[str] = frozenset(
    {
        ".git",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        "node_modules",
        ".tox",
        ".eggs",
        ".venv",
        "venv",
        ".cache",
    }
)


def should_skip_dir(name: str) -> bool:
    """Return True if *name* is an unconditionally-skipped directory."""
    if name in ALWAYS_SKIP_NAMES:
        return True
    # Glob-style patterns that can't go in the frozenset
    if name.endswith(".egg-info"):
        return True
    return False


# ── links and folders of the system ──────────────────────────────────

# What the kernel shows as files: processes and devices, not things on a disk.
SYSTEM_FOLDERS: tuple[str, ...] = ("/proc", "/sys") if os.name == "posix" else ()


def leads_elsewhere(entry: os.DirEntry) -> bool:
    """Whether a folder's ``entry`` is a link, or a junction of Windows."""
    if entry.is_symlink():
        return True
    if os.name != "nt":
        return False
    is_junction = getattr(entry, "is_junction", None)
    if is_junction is not None:
        return is_junction()
    tag = entry.stat(follow_symlinks=False).st_reparse_tag
    return tag == stat.IO_REPARSE_TAG_MOUNT_POINT


def real_place(path: str | Path) -> str:
    """Where ``path`` really is, in a form to compare."""
    return os.path.normcase(os.path.realpath(path))


def place_in(place: str, name: str) -> str:
    """The real place of the entry ``name``, which is no link, of the folder ``place``."""
    return os.path.join(place, os.path.normcase(name))


def holds(folder: str, place: str) -> bool:
    """Whether the real ``place`` is ``folder`` or lies in it."""
    return place == folder or place.startswith(os.path.join(folder, ""))


def system_folder(place: str, start: str) -> str:
    """The folder of the system that ``place`` is in, for a search from ``start``.

    Empty when there is none, or when the search starts inside of it.
    """
    for one in SYSTEM_FOLDERS:
        if holds(one, place) and not holds(one, start):
            return one
    return ""


# ── walkers ──────────────────────────────────────────────────────────


class _Folder(NamedTuple):
    path: Path
    # Relative to the start with forward slashes, and one at the end.
    rel: str
    real: str


@dataclass
class Watch:
    """Ends one walk early, and knows what that walk has left out.

    ``until`` is the ``time.monotonic()`` at which it ends by itself, with ``cut`` set
    then; :meth:`stop` ends it from any thread.
    """

    until: float = math.inf
    cut: bool = False
    # Folders of the system that were not entered.
    system: list[str] = field(default_factory=list)
    # Links to folders that were searched under another name.
    linked: list[Path] = field(default_factory=list)
    _stopped: threading.Event = field(default_factory=threading.Event)
    _at: Path | None = None
    _ahead: tuple[Sequence[_Folder], ...] = ()

    def stop(self) -> None:
        self._stopped.set()

    def over(self) -> bool:
        """Whether to end now."""
        if self._stopped.is_set():
            return True
        self.cut = self.cut or time.monotonic() > self.until
        return self.cut

    def unfinished(self) -> list[Path]:
        """The folders not entered or not read to their end so far, the highest first."""
        ahead = [one.path for part in self._ahead for one in part]
        ahead.sort(key=lambda path: (len(path.parts), str(path).lower()))
        return ahead if self._at is None else [self._at, *ahead]


def _folders(
    root: Path, ignore: GitIgnoreFilter | None, show_hidden: bool, watch: Watch
) -> Iterator[tuple[Path, str, list[os.DirEntry]]]:
    """Each folder below *root* with its relative path and the files to look at.

    Depth first by name; folders that only links lead to come last.
    """
    if ignore and ignore.is_ignored(root, True):
        return
    start = real_place(root)
    entered: set[str] = set()
    ahead, links = [_Folder(root, "", start)], deque()
    watch._ahead = (ahead, links)
    while (ahead or links) and not watch.over():
        by_link = not ahead
        current, rel_dir, real = links.popleft() if by_link else ahead.pop()
        if real in entered:
            if by_link:
                watch.linked.append(current)
            continue
        entered.add(real)
        watch._at = current
        try:
            entries = list(scandir(current))
        except OSError:
            entries = []

        # One hoisted ignore-checker per directory; per entry it only
        # matches the entry name against precomputed rule prefixes.
        check = ignore.prepare_dir(current) if ignore else None

        files: list[os.DirEntry] = []
        below: list[_Folder] = []
        for entry in entries:
            name = entry.name
            # Hidden check (before always-skip so .git is caught either way)
            if not show_hidden and name.startswith("."):
                continue
            if should_skip_dir(name):
                continue
            try:
                is_dir = entry.is_dir()
                is_link = is_dir and leads_elsewhere(entry)
            except OSError:
                continue
            if check is not None and check(name, is_dir):
                continue
            if not is_dir:
                files.append(entry)
                continue
            place = real_place(entry.path) if is_link else place_in(real, name)
            if system := system_folder(place, start):
                if system not in watch.system:
                    watch.system.append(system)
                continue
            folder = _Folder(Path(entry.path), f"{rel_dir}{name}/", place)
            if not is_link:
                below.append(folder)
            elif not holds(place, real) and not holds(place, start):
                links.append(folder)

        yield current, rel_dir, files
        watch._at = None
        below.sort(key=lambda one: one.path.name.lower(), reverse=True)
        ahead.extend(below)


def _walk(
    root: Path,
    *,
    gitignore: bool,
    show_hidden: bool,
    cap: int,
    watch: Watch | None = None,
    _ignore: GitIgnoreFilter | None = None,
) -> Iterator[tuple[Path, str, os.DirEntry]]:
    """Every file of a walk as ``(path, relpath, entry)``.

    *relpath* is the path relative to *root* with forward slashes and
    *entry* is the raw ``os.DirEntry`` — its cached ``stat()`` stays
    usable after the scandir listing closed, so callers can stat only
    the entries they actually keep.
    """
    ignore = (_ignore or GitIgnoreFilter(root)) if gitignore else None
    count = 0
    for _folder, rel_dir, files in _folders(
        root, ignore, show_hidden, watch or Watch()
    ):
        for entry in files:
            yield Path(entry.path), f"{rel_dir}{entry.name}", entry
            count += 1
            if cap and count >= cap:
                return


def walk_files(
    root: Path,
    *,
    gitignore: bool = True,
    show_hidden: bool = False,
    cap: int = 0,
    watch: Watch | None = None,
) -> Iterator[Path]:
    """Yield files under *root*, skipping ignored subtrees.

    Uses iterative DFS over ``os.scandir`` listings.  Unconditionally
    skips ``ALWAYS_SKIP_NAMES`` directories and respects scoped
    ``.gitignore`` rules through :class:`GitIgnoreFilter`.

    Parameters
    ----------
    root:
        Starting directory.
    gitignore:
        Parse and respect ``.gitignore`` files (default ``True``).
    show_hidden:
        Include dot-files / dot-dirs (default ``False``).
    cap:
        Stop after yielding this many files (0 = unlimited).
    watch:
        Ends the walk early and holds what it left out.
    """
    for path, _rel, _entry in _walk(
        root, gitignore=gitignore, show_hidden=show_hidden, cap=cap, watch=watch
    ):
        yield path


def walk_dirs(
    root: Path,
    *,
    gitignore: bool = True,
    show_hidden: bool = False,
    watch: Watch | None = None,
) -> Iterator[Path]:
    """Yield directories under *root* (including *root* itself).

    Same filtering as :func:`walk_files` but yields directories instead
    of files.  Useful when the caller wants to run per-directory globs.
    """
    ignore = GitIgnoreFilter(root) if gitignore else None
    for folder, _rel, _files in _folders(root, ignore, show_hidden, watch or Watch()):
        yield folder


# ── glob-aware file iteration ────────────────────────────────────────


def iter_matching_files(
    base: Path,
    pattern: str,
    *,
    gitignore: bool = True,
    cap: int = 0,
    watch: Watch | None = None,
) -> Iterator[Path]:
    """Yield files matching a glob *pattern* under *base*.

    Recursive patterns use a single walk of the pattern's literal
    prefix subtree and match full base-relative paths, with either
    slash style accepted as a separator.  Non-recursive patterns
    delegate to ``Path.glob()``, one folder at a time.

    Parameters
    ----------
    base:
        Root directory for the search.
    pattern:
        Glob pattern, e.g. ``**/*.py``, ``src/**/*.{ts,tsx}``, ``*.md``.
    gitignore:
        Respect ``.gitignore`` when walking (default ``True``).
    cap:
        Stop after yielding this many files (0 = unlimited).
    watch:
        Ends the search early and holds what it left out.
    """
    for path, _rel, _stat in _iter_matching(
        base, pattern, gitignore=gitignore, cap=cap, watch=watch, want_stat=False
    ):
        yield path


def iter_matching_files_stat(
    base: Path,
    pattern: str,
    *,
    gitignore: bool = True,
    cap: int = 0,
    watch: Watch | None = None,
) -> Iterator[tuple[Path, "os.stat_result | None"]]:
    """Like :func:`iter_matching_files` but yields ``(path, stat)`` pairs.

    The stat comes from the same traversal that found the file (free on
    Windows, where scandir already returned the metadata), so callers
    can order or filter by mtime/size without re-stating every path.
    *stat* may be ``None`` in the rare case the metadata is unavailable
    mid-walk.
    """
    for path, _rel, found in _iter_matching(
        base, pattern, gitignore=gitignore, cap=cap, watch=watch, want_stat=True
    ):
        yield path, found


def _by_level(folder: Path, parts: Sequence[str], watch: Watch) -> Iterator[Path]:
    """What ``folder`` holds under the pattern of ``parts``, one for each level."""
    if len(parts) == 1:
        yield from folder.glob(parts[0])
        return
    for below in folder.glob(parts[0]):
        if watch.over():
            return
        if os.path.isdir(below):
            yield from _by_level(below, parts[1:], watch)


def _not_recursive(base: Path, pattern: str, watch: Watch) -> Iterator[Path]:
    """``base.glob(pattern)`` that ends as soon as ``watch`` is over."""
    levels = PurePath(pattern)
    if levels.anchor or len(levels.parts) < 2:
        return base.glob(pattern)
    return _by_level(base, levels.parts, watch)


def _iter_matching(
    base: Path,
    pattern: str,
    *,
    gitignore: bool,
    cap: int,
    watch: Watch | None,
    want_stat: bool,
) -> Iterator[tuple[Path, str, "os.stat_result | None"]]:
    """Shared implementation; yields ``(path, base-relative relpath, stat)``."""
    watch = watch or Watch()
    ignore = GitIgnoreFilter(base) if gitignore else None
    patterns = without_braces(pattern)

    if "**" not in pattern:
        # Non-recursive — Path.glob is fast, no deep walking needed
        count = 0
        seen: set[Path] = set()
        for f in chain.from_iterable(_not_recursive(base, p, watch) for p in patterns):
            if watch.over():
                return
            if f in seen:
                continue
            seen.add(f)
            try:
                if not f.is_file():
                    continue
                if ignore and ignore.is_ignored(f, False):
                    continue
                status = f.stat() if want_stat else None
            except (PermissionError, OSError):
                continue
            yield f, f.name, status
            count += 1
            if cap and count >= cap:
                return
        return

    # Recursive pattern. Use only complete literal directory segments
    # before the first wildcard as a cheap walk-root narrowing, then
    # walk that subtree once and match each file's full *base-relative*
    # path against the COMPLETE pattern.
    #
    # Two correctness reasons for matching the whole pattern via
    # ``_walk`` rather than per-directory ``Path.glob(suffix)``:
    #   * matching the whole pattern (not the post-split suffix) is what
    #     makes leading and intermediate "**/" segments work — e.g.
    #     "**/c/**/*.py" must match "a/b/c/y.py" at any depth.
    #   * ``_walk`` filters ignored *files* against .gitignore, not
    #     just ignored directories — ``Path.glob`` would leak them.
    pattern = pattern.replace("\\", "/")
    literal_parts = []
    for part in pattern.split("/")[:-1]:
        if any(char in part for char in "*?[{"):
            break
        literal_parts.append(part)
    prefix = "/".join(literal_parts)

    walk_root = base / prefix if prefix else base
    if not walk_root.is_dir():
        return

    rel_prefix = f"{prefix}/" if prefix else ""
    matchers = [_glob_to_regex(one) for one in patterns]
    count = 0
    # The walk already carries POSIX relpaths, so match candidates are
    # plain string concats — no per-file ``relative_to`` round-trip.
    # The filter is rooted at *base* so rules anchored outside the
    # narrowed walk root still apply.
    # Stats are taken only from matched entries: on Windows the
    # DirEntry serves them from the scandir cache (free), on POSIX it
    # costs one syscall per match — the same count as statching the
    # collected subset after a full traversal, without the extra pass.
    for _path, rel, entry in _walk(
        walk_root,
        gitignore=gitignore,
        show_hidden=False,
        cap=0,
        watch=watch,
        _ignore=ignore,
    ):
        rel = f"{rel_prefix}{rel}"
        if not any(matcher.match(rel) for matcher in matchers):
            continue
        status = None
        if want_stat:
            try:
                status = entry.stat()
            except (PermissionError, OSError):
                status = None
        yield _path, rel, status
        count += 1
        if cap and count >= cap:
            return


# ── internal glob pattern matcher ────────────────────────────────────

_BRACES = re.compile(r"\{([^{}]*,[^{}]*)\}")


def without_braces(pattern: str) -> list[str]:
    """The patterns that ``pattern`` stands for: ``*.{md,txt}`` is ``*.md`` and ``*.txt``.

    Braces without a comma are part of a name.
    """
    left, done = [pattern], []
    while left:
        one = left.pop(0)
        if (found := _BRACES.search(one)) is None:
            done.append(one)
            continue
        before, after = one[: found.start()], one[found.end() :]
        left += [f"{before}{part}{after}" for part in found.group(1).split(",")]
    return list(dict.fromkeys(done))


def _glob_to_regex(pattern: str) -> re.Pattern[str]:
    """Convert a glob pattern (with ``**`` support) to a compiled regex."""
    pattern = pattern.replace("\\", "/")
    result = ""
    i = 0
    n = len(pattern)
    while i < n:
        c = pattern[i]
        if c == "*":
            if i + 1 < n and pattern[i + 1] == "*":
                # ** — match any path segments
                if i + 2 < n and pattern[i + 2] == "/":
                    result += "(?:.+/)?"
                    i += 3
                else:
                    result += ".*"
                    i += 2
            else:
                result += "[^/]*"
                i += 1
        elif c == "?":
            result += "[^/]"
            i += 1
        elif c == "[":
            end = i + 1
            if end < n and pattern[end] == "!":
                end += 1
            if end < n and pattern[end] == "]":
                end += 1
            while end < n and pattern[end] not in "]/":
                end += 1
            if end == n or pattern[end] == "/":
                result += r"\["
                i += 1
            else:
                # Reuse stdlib range/negation/escaping rules, but a class
                # must never consume a path separator. Remove only the
                # terminal anchor (Python 3.14 spells it \z, older: \Z).
                translated = fnmatch.translate(pattern[i : end + 1])
                result += "(?!/)" + translated.removesuffix(r"\Z").removesuffix(r"\z")
                i = end + 1
        elif c in r".+^${}|()[]\\":
            result += "\\" + c
            i += 1
        else:
            result += c
            i += 1
    return re.compile(result + "$")


def _glob_match(path: str, pattern: str) -> bool:
    """Match a forward-slash relative path against a glob pattern."""
    return bool(_glob_to_regex(pattern).match(path))
