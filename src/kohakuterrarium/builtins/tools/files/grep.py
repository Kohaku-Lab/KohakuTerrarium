"""Regex search over text files with gitignore-aware traversal."""

import asyncio
import io
import os
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.tools.files.missing import file_not_found
from kohakuterrarium.builtins.tools.files.searching import left_out, watch_for
from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolResult,
    resolve_tool_path,
)
from kohakuterrarium.session.files import is_session_database
from kohakuterrarium.utils.file.guard import (
    SAMPLE_BYTES,
    has_binary_name,
    looks_binary,
)
from kohakuterrarium.utils.file.listing import fold_paths, shown_folder, shown_path
from kohakuterrarium.utils.file.text.encoding import encoding_of, shown
from kohakuterrarium.utils.file.walk import Watch, iter_matching_files
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.timeouts import resolve_timeout_arg

logger = get_logger(__name__)

# A file up to this size is read at once, a larger one in batches of lines.
_AT_ONCE = 4 * 1024 * 1024
_READ_BATCH_SIZE = 64 * 1024
# Of longer lines only the part around the match is shown.
_WHOLE_LINE = 500
_BEFORE = 100
_AROUND = 400


@register_builtin("grep")
class GrepTool(BaseTool):
    """Search text files with a regular expression and optional glob filter."""

    works = "there"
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
        case_insensitive = args.get("ignore_case", False)
        follow_gitignore = str(args.get("gitignore", "true")).lower() not in (
            "false",
            "no",
            "0",
        )
        seconds, wrong = resolve_timeout_arg(args, self.config.timeout)
        if wrong:
            return ToolResult(error=wrong)

        try:
            flags = re.IGNORECASE if case_insensitive else 0
            regex = re.compile(pattern, flags)
        except re.error as e:
            return ToolResult(error=f"Invalid regex: {e}")

        folder = context.working_dir.resolve() if context else None
        watch = watch_for(seconds)
        try:
            if base.is_file():
                files_iter = iter([base])
            else:
                files_iter = iter_matching_files(
                    base, file_pattern, gitignore=follow_gitignore, watch=watch
                )

            if context and context.path_guard:
                files_iter = context.path_guard.finds(files_iter)

            search = _Search(regex, folder, limit, watch)
            try:
                await asyncio.to_thread(search.run, files_iter)
            finally:
                watch.stop()
            matches, files_searched = search.found, search.files
            # The reported total becomes a lower bound at the cap, trading
            # exhaustive counts for bounded traversal on large repositories.
            hit_cap = len(matches) >= limit

            lines = [f"{match.line}: {match.content}" for match in matches]
            searched = f"{files_searched} files"
            if base.is_file():
                # The one file is named once, below its matches.
                searched = shown_path(base, folder)
            else:
                first, files = fold_paths([match.file for match in matches])
                lines = [f"{file}:{line}" for file, line in zip(files, lines)]
                lines = [first, *lines] if first else lines
                if matches and not hit_cap:
                    found = len({match.file for match in matches})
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
                last = f"({len(matches)} matches in {searched})"
            if notes := left_out(watch, seconds, folder, found=bool(matches)):
                last += f"\n{notes}"
            output = "\n".join([*lines, "", last] if lines else [last])

            logger.debug(
                "Grep search",
                pattern=pattern,
                matches=len(matches),
                files=files_searched,
            )

            return ToolResult(output=output, exit_code=0)

        except Exception as e:
            logger.error("Grep failed", error=str(e))
            return ToolResult(error=str(e))


@dataclass(frozen=True)
class _Match:
    file: str
    line: int
    content: str


@dataclass
class _Search:
    """One search through files, in a thread of its own, until ``watch`` ends it."""

    regex: re.Pattern[str]
    folder: Path | None
    limit: int
    watch: Watch
    found: list[_Match] = field(default_factory=list)
    # How many text files were looked at.
    files: int = 0
    # The pattern when it is a plain word or several, which a match has to hold.
    _word: str = ""

    def __post_init__(self) -> None:
        pattern = self.regex.pattern
        is_plain = re.escape(pattern).replace("\\ ", " ") == pattern
        if is_plain and not self.regex.flags & (re.IGNORECASE | re.VERBOSE):
            self._word = pattern

    def run(self, paths: Iterable[Path]) -> None:
        """Search ``paths`` until there are as many matches as asked for (blocking)."""
        for path in paths:
            if self.watch.over():
                return
            # A pipe or a device would block at the first read; Windows has none.
            if os.name == "posix" and not path.is_file():
                continue
            lines = self._lines_of(path)
            if lines is None:
                continue
            self.files += 1
            if lines:
                name = shown_path(path, self.folder)
                self.found += [_Match(name, number, text) for number, text in lines]
            if len(self.found) >= self.limit:
                return

    def _lines_of(self, path: Path) -> list[tuple[int, str]] | None:
        """The first lines of ``path`` that match; None when it is no text file.

        A session is known by its name, unopened: closing a file that KT has open as a
        database takes the locks of the database.
        """
        if is_session_database(path.name) or has_binary_name(path):
            return None
        try:
            with open(path, "rb", buffering=0) as file:
                at_once = os.fstat(file.fileno()).st_size <= _AT_ONCE
                raw = file.readall() if at_once else file.read(SAMPLE_BYTES)
            if looks_binary(raw[:SAMPLE_BYTES]):
                return None
            text = _plain_text(raw) if at_once else None
            if text is not None:
                if self._word and self._word not in text:
                    return []
                return self._matching(io.StringIO(text), 0)
            try:
                return self._in_batches(path, "utf-8-sig")
            except UnicodeDecodeError:
                return self._in_batches(path, encoding_of(path).codec)
        except Exception as e:
            logger.warning(
                "Failed to search file for matches", error=str(e), exc_info=True
            )
            return []

    def _in_batches(self, path: Path, codec: str) -> list[tuple[int, str]]:
        """The first lines that match, of a large file or one that may not be UTF-8.

        Raises ``UnicodeDecodeError`` when the file turns out to be no UTF-8.
        """
        found: list[tuple[int, str]] = []
        number = 0
        errors = "strict" if codec == "utf-8-sig" else "surrogateescape"
        with open(path, encoding=codec, errors=errors) as file:
            while lines := file.readlines(_READ_BATCH_SIZE):
                if not number and "\0" in lines[0] and errors == "strict":
                    raise UnicodeDecodeError(codec, b"\0", 0, 1, "UTF-16")
                found += self._matching(lines, number, len(found))
                number += len(lines)
                if self.watch.over() or len(self.found) + len(found) >= self.limit:
                    break
        return found

    def _matching(
        self, lines: Iterable[str], before: int, held: int = 0
    ) -> list[tuple[int, str]]:
        """Those of ``lines`` that match, with their numbers after ``before`` others."""
        free = self.limit - len(self.found) - held
        found: list[tuple[int, str]] = []
        search = self.regex.search
        for number, line in enumerate(lines, before + 1):
            if (match := search(line)) is not None:
                found.append((number, _part_with(line.rstrip(), match.start())))
                if len(found) >= free:
                    break
        return found


def _plain_text(raw: bytes) -> str | None:
    """The text of a whole file with ``\\n`` for every line end; None unless it is UTF-8
    without null bytes."""
    if b"\0" in raw:
        return None
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None
    return text.replace("\r\n", "\n").replace("\r", "\n") if "\r" in text else text


def _part_with(line: str, at: int) -> str:
    """``line``, or of a long one the part around ``at`` and how long it is."""
    if len(line) <= _WHOLE_LINE:
        return shown(line)
    start = max(0, min(at - _BEFORE, len(line) - _AROUND))
    part = shown(line[start : start + _AROUND])
    return f"{'... ' if start else ''}{part} ... (line of {len(line)} characters)"
