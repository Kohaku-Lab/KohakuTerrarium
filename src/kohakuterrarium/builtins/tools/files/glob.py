"""Find files with gitignore-aware, bounded glob traversal."""

import asyncio
import os
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.tools.files.missing import folder_not_found
from kohakuterrarium.builtins.tools.files.searching import left_out, watch_for
from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolResult,
    resolve_tool_path,
)
from kohakuterrarium.utils.file.guard import PathBoundaryGuard
from kohakuterrarium.utils.file.listing import fold_paths, shown_folder, shown_path
from kohakuterrarium.utils.file.walk import Watch, iter_matching_files_stat
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.timeouts import resolve_timeout_arg

logger = get_logger(__name__)


def split_pattern(folder: str, pattern: str) -> tuple[str, str]:
    """The folder to search and the pattern below it; a pattern may name both."""
    parts = pattern.replace("\\", "/").split("/")
    drive = os.name == "nt" and parts[0].endswith(":")
    if not drive and not pattern.startswith(("/", "\\", "~")):
        return folder, pattern
    fixed = 0
    while fixed < len(parts) - 1 and not any(sign in parts[fixed] for sign in "*?[{"):
        fixed += 1
    return "/".join(parts[:fixed]) + "/", "/".join(parts[fixed:])


@register_builtin("glob")
class GlobTool(BaseTool):
    """Find files by glob pattern and sort them by modification time."""

    works = "there"
    changes_nothing = True
    needs_context = True

    @property
    def tool_name(self) -> str:
        return "glob"

    @property
    def description(self) -> str:
        return (
            "Find files by path pattern, newest first. Use it when you know part of a "
            "name or the extension. Not for searching file contents - use grep."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        """Find files matching pattern."""
        context = kwargs.get("context")

        pattern = args.get("pattern", "")
        if not pattern:
            return ToolResult(error="No pattern provided")

        base_path, pattern = split_pattern(args.get("path") or ".", pattern)
        base = resolve_tool_path(base_path, context)

        if context and context.path_guard:
            msg = context.path_guard.check(str(base))
            if msg:
                return ToolResult(error=msg)

        if not base.exists():
            return ToolResult(error=folder_not_found(base_path, context))

        limit = int(args.get("limit", 100))
        follow_gitignore = str(args.get("gitignore", "true")).lower() not in (
            "false",
            "no",
            "0",
        )
        seconds, wrong = resolve_timeout_arg(args, self.config.timeout)
        if wrong:
            return ToolResult(error=wrong)

        watch = watch_for(seconds)
        folder = context.working_dir.resolve() if context else None
        try:
            output = await asyncio.to_thread(
                self._find_files,
                base,
                pattern,
                limit,
                follow_gitignore,
                watch,
                context.path_guard if context else None,
                folder,
            )
        except Exception as e:
            logger.error("Glob failed", error=str(e))
            return ToolResult(error=str(e))
        finally:
            watch.stop()
        nothing = f"(no matches below {shown_folder(base, folder)})"
        notes = left_out(watch, seconds, folder, found=bool(output))
        output = output or nothing
        return ToolResult(
            output=f"{output}\n\n{notes}" if notes else output, exit_code=0
        )

    def _find_files(
        self,
        base: Path,
        pattern: str,
        limit: int,
        follow_gitignore: bool,
        watch: Watch,
        guard: PathBoundaryGuard | None = None,
        folder: Path | None = None,
    ) -> str:
        """The matching files as text, newest first; empty without any (blocking)."""
        # Collection exceeds the display limit to preserve useful recency sorting,
        # while retaining an upper bound for large trees.
        cap = max(limit * 10, 5_000) if limit > 0 else 50_000

        entries: list[tuple[Path, os.stat_result | None]] = list(
            iter_matching_files_stat(
                base,
                pattern,
                gitignore=follow_gitignore,
                cap=cap,
                watch=watch,
            )
        )
        hit_cap = len(entries) >= cap
        if guard is not None:
            shown = set(guard.finds(path for path, _stat in entries))
            entries = [entry for entry in entries if entry[0] in shown]

        # Stats were carried out of the walk itself (free on Windows);
        # a file that vanished mid-walk sorts oldest instead of failing
        # the whole search.
        entries.sort(
            key=lambda e: e[1].st_mtime if e[1] is not None else 0.0, reverse=True
        )

        total = len(entries)
        if limit > 0 and total > limit:
            entries = entries[:limit]

        first, lines = fold_paths([shown_path(match, folder) for match, _ in entries])
        output = "\n".join([first, *lines] if first else lines)

        if hit_cap:
            output += (
                f"\n\n... (showing {len(entries)} of {total} collected, "
                f"capped at {cap}; more may exist — narrow your pattern)"
            )
        elif total > len(entries):
            output += (
                f"\n\n... ({total} total, showing {len(entries)}; a larger limit "
                "shows more)"
            )

        logger.debug(
            "Glob search",
            pattern=pattern,
            matches=len(entries),
        )

        return output
