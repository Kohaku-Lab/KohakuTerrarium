"""Regex search over text files with gitignore-aware traversal."""

import asyncio
import os
import re
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.tools.arguments import ArgumentError, bool_value
from kohakuterrarium.builtins.tools.files.binary import is_not_text
from kohakuterrarium.builtins.tools.files.missing import file_not_found
from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolResult,
    resolve_tool_path,
)
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.file.listing import fold_paths, shown_folder, shown_path
from kohakuterrarium.utils.file.text.encoding import encoding_of, shown
from kohakuterrarium.utils.file.walk import iter_matching_files
from kohakuterrarium.utils.logging import get_logger

aiofiles = deferred_module("aiofiles")

logger = get_logger(__name__)

_READ_BATCH_SIZE = 64 * 1024
# Of longer lines only the part around the match is shown.
_WHOLE_LINE = 500
_BEFORE = 100
_AROUND = 400


@register_builtin("grep")
class GrepTool(BaseTool):
    """Search text files with a regular expression and optional glob filter."""

    changes_nothing = True
    needs_context = True
    path_arguments = {"path": "read"}

    @property
    def tool_name(self) -> str:
        return "grep"

    @property
    def description(self) -> str:
        return (
            "Search file contents by regex. Use it to find where something is defined, "
            "used or mentioned. Not for finding files by name - use glob."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        """Search files for pattern."""
        context = kwargs.get("context")

        pattern = args.get("pattern", "")
        if not pattern:
            return ToolResult(error="No pattern provided")

        base_path = args.get("path", ".")
        base = resolve_tool_path(base_path, context)

        if context and context.path_guard:
            msg = context.path_guard.check(str(base))
            if msg:
                return ToolResult(error=msg)

        if not base.exists():
            return ToolResult(
                error=await file_not_found(base_path, base, context, "Path")
            )

        file_pattern = args.get("glob", "**/*")
        limit_arg = args.get("limit", 50)
        if isinstance(limit_arg, bool) or not isinstance(limit_arg, (int, str)):
            return ToolResult(error="limit must be a positive integer")
        try:
            limit = int(limit_arg)
        except ValueError:
            return ToolResult(error="limit must be a positive integer")
        if limit <= 0:
            return ToolResult(error="limit must be a positive integer")
        try:
            case_insensitive = bool_value(args.get("ignore_case"), "ignore_case")
        except ArgumentError as e:
            return ToolResult(error=str(e))
        follow_gitignore = str(args.get("gitignore", "true")).lower() not in (
            "false",
            "no",
            "0",
        )

        try:
            flags = re.IGNORECASE if case_insensitive else 0
            regex = re.compile(pattern, flags)
        except re.error as e:
            return ToolResult(error=f"Invalid regex: {e}")

        folder = context.working_dir.resolve() if context else None
        try:
            matches: list[dict[str, Any]] = []
            total_matches = 0
            files_searched = 0
            hit_cap = False

            if base.is_file():
                files_iter = iter([base])
            else:
                files_iter = iter_matching_files(
                    base, file_pattern, gitignore=follow_gitignore
                )

            if context and context.path_guard:
                files_iter = context.path_guard.finds(files_iter)

            # iter_matching_files yields non-directory entries; the
            # single-file branch checked base.is_file() above. On POSIX
            # that can still include FIFOs/sockets/devices, which would
            # block forever on open() — the baseline filtered them via
            # is_file(), keep that guard there. NTFS cannot hold them,
            # so Windows skips the stat entirely.
            for file_path in files_iter:
                if os.name == "posix" and not file_path.is_file():
                    continue

                if is_not_text(file_path):
                    continue

                files_searched += 1

                file_matches = await _search_single_file(
                    file_path, regex, folder, limit - len(matches)
                )
                for m in file_matches:
                    total_matches += 1
                    if len(matches) < limit:
                        matches.append(m)

                # The reported total becomes a lower bound at the cap, trading
                # exhaustive counts for bounded traversal on large repositories.
                if total_matches >= limit:
                    hit_cap = True
                    break

            lines = [f"{match['line']}: {match['content']}" for match in matches]
            searched = f"{files_searched} files"
            if base.is_file():
                # The one file is named once, below its matches.
                searched = shown_path(base, folder)
            else:
                first, files = fold_paths([match["file"] for match in matches])
                lines = [f"{file}:{line}" for file, line in zip(files, lines)]
                lines = [first, *lines] if first else lines
                if matches and not hit_cap:
                    found = len({match["file"] for match in matches})
                    searched = f"{found} of {files_searched} files"
                elif not matches:
                    searched += f" below {shown_folder(base, folder)}"

            if hit_cap:
                last = (
                    f"(Showing {len(matches)} matches from "
                    f"{searched}; more may exist. "
                    "Narrow your pattern or glob, or set a larger limit.)"
                )
            else:
                last = f"({total_matches} matches in {searched})"
            output = "\n".join([*lines, "", last] if lines else [last])

            logger.debug(
                "Grep search",
                pattern=pattern,
                matches=total_matches,
                files=files_searched,
            )

            return ToolResult(output=output, exit_code=0)

        except Exception as e:
            logger.error("Grep failed", error=str(e))
            return ToolResult(error=str(e))


async def _search_single_file(
    path: Path,
    regex: re.Pattern[str],
    folder: Path | None,
    remaining_limit: int,
) -> list[dict[str, Any]]:
    """Return line-oriented regex matches from one text file."""
    if remaining_limit <= 0:
        return []
    try:
        shown_as = shown_path(path, folder)
        try:
            lines = await _matching_lines(path, regex, remaining_limit, "utf-8-sig")
        except UnicodeDecodeError:
            codec = (await asyncio.to_thread(encoding_of, path)).codec
            lines = await _matching_lines(path, regex, remaining_limit, codec)
        return [{"file": shown_as, "line": n, "content": text} for n, text in lines]
    except Exception as e:
        logger.warning("Failed to search file for matches", error=str(e), exc_info=True)
        return []


async def _matching_lines(
    path: Path, regex: re.Pattern[str], limit: int, codec: str
) -> list[tuple[int, str]]:
    """The first lines that match, with their numbers.

    Raises ``UnicodeDecodeError`` when the file turns out to be no UTF-8.
    """
    found: list[tuple[int, str]] = []
    errors = "strict" if codec == "utf-8-sig" else "surrogateescape"
    async with aiofiles.open(path, encoding=codec, errors=errors) as file:
        number = 0
        while lines := await file.readlines(_READ_BATCH_SIZE):
            if not number and "\0" in lines[0] and errors == "strict":
                raise UnicodeDecodeError(codec, b"\0", 0, 1, "UTF-16")
            for line in lines:
                number += 1
                if (match := regex.search(line)) is None:
                    continue
                found.append((number, _part_with(line.rstrip(), match.start())))
                if len(found) >= limit:
                    return found
    return found


def _part_with(line: str, at: int) -> str:
    """``line``, or of a long one the part around ``at`` and how long it is."""
    if len(line) <= _WHOLE_LINE:
        return shown(line)
    start = max(0, min(at - _BEFORE, len(line) - _AROUND))
    part = shown(line[start : start + _AROUND])
    return f"{'... ' if start else ''}{part} ... (line of {len(line)} characters)"
