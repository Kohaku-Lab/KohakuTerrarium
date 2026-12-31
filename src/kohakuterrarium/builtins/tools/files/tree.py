"""Directory tree listings with optional Markdown frontmatter summaries."""

import asyncio
import os
import re
import sys
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.tools.files.missing import folder_not_found
from kohakuterrarium.builtins.tools.files.searching import watch_for
from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolResult,
    resolve_tool_path,
)
from kohakuterrarium.utils.file.guard import PathBoundaryGuard
from kohakuterrarium.utils.file.ignore import GitIgnoreFilter
from kohakuterrarium.utils.file.walk import (
    Watch,
    holds,
    leads_elsewhere,
    place_in,
    real_place,
    should_skip_dir,
    system_folder,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_FRONTMATTER_CHARS = 8192
_NAMED = 5
FRONTMATTER_PATTERN = re.compile(r"^---\s*\n(.*?)\n---", re.DOTALL)


def parse_frontmatter(content: str) -> dict[str, Any]:
    """Parse the supported scalar and list subset of YAML frontmatter."""
    match = FRONTMATTER_PATTERN.match(content)
    if not match:
        return {}

    frontmatter = {}
    yaml_content = match.group(1)

    for line in yaml_content.split("\n"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue

        if ":" in line:
            key, _, value = line.partition(":")
            key = key.strip()
            value = value.strip()

            if value.startswith('"') and value.endswith('"'):
                value = value[1:-1]
            elif value.startswith("'") and value.endswith("'"):
                value = value[1:-1]

            if value.startswith("[") and value.endswith("]"):
                items = value[1:-1].split(",")
                value = [item.strip().strip("\"'") for item in items if item.strip()]

            if value in ("true", "True", "yes", "Yes"):
                value = True
            elif value in ("false", "False", "no", "No"):
                value = False

            frontmatter[key] = value

    return frontmatter


@dataclass
class _Node:
    """One entry of the tree, and those below it that are shown."""

    path: Path
    is_dir: bool = False
    below: list["_Node"] = field(default_factory=list)
    # How many entries of this folder are not shown.
    left_out: int = 0
    problem: str = ""
    # Why a folder is shown and not listed.
    closed: str = ""
    # The real places of this folder and of those it is shown in.
    places: tuple[str, ...] = ()


class _TreeBuilder:
    """Lists a tree level by level, so that a limit cuts the deepest levels first.

    Blocking.
    """

    def __init__(
        self,
        root: Path,
        max_depth: int,
        limit: int,
        show_hidden: bool,
        follow_gitignore: bool,
        watch: Watch,
        guard: PathBoundaryGuard | None = None,
    ):
        self._root = _Node(root, True, places=(real_place(root),))
        self._watch = watch
        self._guard = guard
        self._max_depth = max_depth
        self._show_hidden = show_hidden
        self._ignore = GitIgnoreFilter(root) if follow_gitignore else None
        self._free = limit - 1 if limit > 0 else sys.maxsize
        self.cut = False
        self.skipped: set[str] = set()
        self.ignored: list[str] = []

    def build(self) -> list[str]:
        """The lines below the root."""
        if self._ignore and self._ignore.is_ignored(self._root.path, True):
            return []
        level = [self._root]
        for _ in range(self._max_depth):
            if not level:
                break
            if self._free < len(level):
                self.cut = True
                break
            self._open(level)
            level = [
                node
                for folder in level
                for node in folder.below
                if node.is_dir and not node.closed
            ]
        return list(self._lines(self._root, ""))

    def _open(self, level: list[_Node]) -> None:
        """List the folders of one level; what is free is shared among them."""
        listed = [(folder, self._entries(folder)) for folder in level]
        waiting = len(listed)
        for folder, entries in sorted(listed, key=lambda one: len(one[1])):
            share = self._free // waiting
            waiting -= 1
            if len(entries) > share:
                self.cut = True
                folder.left_out = len(entries) - max(share - 1, 0)
                entries = entries[: max(share - 1, 0)]
            folder.below = entries
            self._free -= len(entries) + bool(folder.left_out or folder.problem)

    def _entries(self, folder: _Node) -> list[_Node]:
        if self._watch.over():
            folder.problem = "not listed"
            return []
        try:
            with os.scandir(folder.path) as listing:
                found = {folder.path / entry.name: entry for entry in listing}
        except OSError as error:
            denied = isinstance(error, PermissionError)
            folder.problem = "permission denied" if denied else str(error.strerror)
            return []
        paths = list(found)
        if not self._show_hidden:
            paths = [path for path in paths if not path.name.startswith(".")]
        if self._guard is not None:
            paths = list(self._guard.finds(paths))
        nodes = [_Node(path, _is_folder(path, found[path])) for path in paths]
        for node in nodes:
            if node.is_dir:
                self._place(node, folder, found[node.path])
        nodes.sort(key=lambda node: (not node.is_dir, node.path.name.lower()))
        ignores = self._ignore.prepare_dir(folder.path) if self._ignore else None
        return [node for node in nodes if self._is_shown(node, ignores)]

    def _place(self, node: _Node, folder: _Node, entry: os.DirEntry) -> None:
        """Note where a folder really is; one that would go round in circles is closed."""
        is_link = leads_elsewhere(entry)
        here = folder.places[-1]
        place = real_place(node.path) if is_link else place_in(here, node.path.name)
        node.places = (*folder.places, place)
        if is_link and any(holds(place, one) for one in folder.places):
            node.closed = "leads to a folder above it"
        elif system_folder(place, self._root.places[0]):
            node.closed = "the system's own, not listed"

    def _is_shown(
        self, node: _Node, ignores: Callable[[str, bool], bool] | None
    ) -> bool:
        name = node.path.name
        if should_skip_dir(name):
            self.skipped.add(name)
            return False
        if ignores is not None and ignores(name, node.is_dir):
            self.ignored.append(name)
            return False
        return True

    def _lines(self, folder: _Node, prefix: str) -> Iterator[str]:
        rest = f"... {folder.left_out} more" if folder.left_out else ""
        rest = f"({folder.problem})" if folder.problem else rest
        for index, node in enumerate(folder.below, start=1):
            last = index == len(folder.below) and not rest
            name = f"{node.path.name}/" if node.is_dir else _described(node.path)
            name += f" ({node.closed})" if node.closed else ""
            yield f"{prefix}{'└── ' if last else '├── '}{name}"
            yield from self._lines(node, prefix + ("    " if last else "│   "))
        if rest:
            yield f"{prefix}└── {rest}"


def _is_folder(path: Path, entry: os.DirEntry) -> bool:
    """Whether ``path`` is a folder or leads to one; its ``entry`` knows it but for links."""
    try:
        is_folder = entry.is_dir()
    except OSError:
        return False
    # The entry of a Windows junction says so also when its target is gone.
    is_junction = getattr(entry, "is_junction", None)
    return path.is_dir() if is_junction is not None and is_junction() else is_folder


def _described(path: Path) -> str:
    """The name of a file, and of a Markdown file what its frontmatter says."""
    if path.suffix not in (".md", ".markdown"):
        return path.name
    try:
        with path.open(encoding="utf-8", errors="ignore") as file:
            head = parse_frontmatter(file.read(_FRONTMATTER_CHARS))
    except OSError:
        return path.name
    about = head.get("summary") or head.get("title") or head.get("description")
    protected = " [protected]" if head.get("protected") else ""
    return f"{path.name}{protected}{f' - {about}' if about else ''}"


def _named(names: Iterable[str]) -> str:
    """A few of ``names`` and how many more there are."""
    names = sorted(names)
    more = len(names) - _NAMED
    return ", ".join(names[:_NAMED]) + (f" and {more} more" if more > 0 else "")


@register_builtin("tree")
class TreeTool(BaseTool):
    """List a bounded directory tree and annotate Markdown metadata."""

    works = "there"
    changes_nothing = True
    needs_context = True
    path_arguments = {"path": "read"}

    @property
    def tool_name(self) -> str:
        return "tree"

    @property
    def description(self) -> str:
        return (
            "List a directory as a tree, respecting .gitignore. Use it to orient in an "
            "unfamiliar project. Not for finding a specific file - use glob."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Directory path"},
                "depth": {"type": "integer", "description": "Max depth (default 3)"},
                "limit": {
                    "type": "integer",
                    "description": "Max output lines (default 100, 0 = unlimited)",
                },
                "hidden": {
                    "type": "boolean",
                    "description": "Include dot-prefixed entries (default false)",
                },
                "gitignore": {
                    "type": "boolean",
                    "description": "Follow .gitignore rules (default true)",
                },
            },
        }

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        """List directory tree with frontmatter summaries."""
        context = kwargs.get("context")

        path_str = args.get("path") or args.get("_body", ".").strip() or "."
        path = resolve_tool_path(path_str, context)

        if context and context.path_guard:
            msg = context.path_guard.check(str(path))
            if msg:
                return ToolResult(error=msg)

        if not path.exists():
            return ToolResult(error=folder_not_found(path_str, context))

        if not path.is_dir():
            return ToolResult(error=f"Not a directory: {path_str}")

        max_depth = int(args.get("depth", 3))
        limit = int(args.get("limit", 100))
        show_hidden = str(args.get("hidden", "false")).lower() in ("true", "yes", "1")
        follow_gitignore = str(args.get("gitignore", "true")).lower() not in (
            "false",
            "no",
            "0",
        )
        seconds = self.config.timeout
        watch = watch_for(seconds)
        try:
            builder = _TreeBuilder(
                root=path,
                max_depth=max_depth,
                limit=limit,
                show_hidden=show_hidden,
                follow_gitignore=follow_gitignore,
                watch=watch,
                guard=context.path_guard if context else None,
            )
            # The root label preserves the caller's path spelling; resolving "."
            # to the working-directory basename would change the requested view.
            root = path_str if path_str == "." else path_str.rstrip("/") + "/"
            lines = [root, *await asyncio.to_thread(builder.build)]
            if builder.cut:
                lines.append(
                    f"(Cut at {limit} lines, the deepest levels first. A larger limit, "
                    "or path= of one folder, shows more.)"
                )
            if watch.cut:
                lines.append(
                    f"(Cut after {seconds:g} s. path= of one folder shows more.)"
                )
            if builder.skipped:
                lines.append(f"(Never listed: {_named(builder.skipped)})")
            if builder.ignored:
                lines.append(
                    f"(Left out by .gitignore: {_named(builder.ignored)}; "
                    "gitignore=false shows them)"
                )
            output = "\n".join(lines)

            logger.debug("Tree listing", path=str(path), lines=len(lines))

            return ToolResult(output=output, exit_code=0)

        except Exception as e:
            logger.error("Tree failed", error=str(e))
            return ToolResult(error=str(e))
        finally:
            watch.stop()
