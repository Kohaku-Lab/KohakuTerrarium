"""File editing through exact search/replace or unified diffs."""

import asyncio
import os
import re
import time
from dataclasses import dataclass, field
from difflib import unified_diff
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.tools.files.binary import is_not_text, not_text
from kohakuterrarium.builtins.tools.files.missing import file_not_found, refused
from kohakuterrarium.builtins.tools.files.packaged import package_note
from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolResult,
    resolve_tool_path,
)
from kohakuterrarium.utils.file.atomic import wait_until_free
from kohakuterrarium.utils.file.text.closest import cut, lines_with, not_there
from kohakuterrarium.utils.file.text.change import text_change
from kohakuterrarium.utils.file.guard import check_read_before_write, file_mark
from kohakuterrarium.utils.file.text.encoding import shown
from kohakuterrarium.utils.file.text.form import TextForm, plain_lines, read_form
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

MAX_RESULT_DIFF_LINES = 200
# Of more removed or added lines in a row than this, only the ends are shown.
_WHOLE_RUN = 8
_RUN_START = 4
_SHOWN_CHARS = 200


@dataclass
class DiffHunk:
    """A single hunk from a unified diff."""

    old_start: int
    old_count: int
    new_start: int
    new_count: int
    lines: list[str]
    no_newline: set[int] = field(default_factory=set)


class DiffParseError(Exception):
    """Indicate malformed or inapplicable unified-diff input."""

    pass


def parse_unified_diff(diff_text: str) -> list[DiffHunk]:
    """Parse one file's unified diff, validating each hunk's body counts."""
    lines = diff_text.split("\n")
    hunks: list[DiffHunk] = []
    current: DiffHunk | None = None
    old_count = new_count = 0
    header = re.compile(r"^@@\s*-(\d+)(?:,(\d+))?\s*\+(\d+)(?:,(\d+))?\s*@@")
    for index, line in enumerate(lines):
        if line == r"\ No newline at end of file":
            if current is None or not current.lines:
                raise DiffParseError("Newline marker without a preceding body line")
            position = len(current.lines) - 1
            if position in current.no_newline:
                raise DiffParseError("Duplicate newline marker")
            current.no_newline.add(position)
            continue
        match = header.match(line)
        if match:
            if current and (old_count, new_count) != (
                current.old_count,
                current.new_count,
            ):
                raise DiffParseError("Hunk body does not match declared line counts")
            current = DiffHunk(
                int(match[1]),
                int(match[2]) if match[2] else 1,
                int(match[3]),
                int(match[4]) if match[4] else 1,
                [],
            )
            hunks.append(current)
            old_count = new_count = 0
            continue
        if current is None:
            if line.startswith(("--- ", "+++ ", "diff --git ", "index ")) or not line:
                continue
            if line.startswith("*** Begin Patch"):
                raise DiffParseError(
                    "This is not a unified diff. Write hunks that begin with "
                    "@@ -line,count +line,count @@, or give `old` and `new`"
                )
            raise DiffParseError("Unexpected content before hunk header")
        if not line and index == len(lines) - 1:
            continue
        if not line or line[0] not in " +-":
            raise DiffParseError("Invalid hunk body line")
        old_count += line[0] in " -"
        new_count += line[0] in " +"
        if old_count > current.old_count or new_count > current.new_count:
            raise DiffParseError("Hunk body exceeds declared line counts")
        current.lines.append(line)
    if current is None:
        raise DiffParseError("No valid hunks found in diff")
    if (old_count, new_count) != (current.old_count, current.new_count):
        raise DiffParseError("Hunk body does not match declared line counts")
    return hunks


def apply_hunks(original: str, hunks: list[DiffHunk]) -> str:
    """Apply non-overlapping hunks with exact range, content and EOF checks."""
    parts = original.split("\n")
    original_lines = [part + "\n" for part in parts[:-1]]
    if parts[-1]:
        original_lines.append(parts[-1])
    output: list[str] = []
    cursor = 0
    previous_start = -1
    for hunk in hunks:
        start = hunk.old_start if hunk.old_count == 0 else hunk.old_start - 1
        end = start + hunk.old_count
        if (
            start < cursor
            or start == previous_start
            or start < 0
            or end > len(original_lines)
        ):
            raise DiffParseError(
                "Hunk range is overlapping, out of order or outside file"
            )
        old_lines: list[str] = []
        new_lines: list[str] = []
        for index, line in enumerate(hunk.lines):
            text = line[1:] + ("" if index in hunk.no_newline else "\n")
            if line[0] in " -":
                old_lines.append(text)
            if line[0] in " +":
                new_lines.append(text)
        if (len(old_lines), len(new_lines)) != (hunk.old_count, hunk.new_count):
            raise DiffParseError("Hunk body does not match declared line counts")
        if original_lines[start:end] != old_lines:
            raise DiffParseError(_mismatch(original_lines[start:end], old_lines, start))
        output.extend(original_lines[cursor:start])
        new_start = hunk.new_start if hunk.new_count == 0 else hunk.new_start - 1
        if new_start != len(output):
            raise DiffParseError("New hunk coordinates do not match preceding changes")
        output.extend(new_lines)
        cursor = end
        previous_start = start
    output.extend(original_lines[cursor:])
    if any(not line.endswith("\n") for line in output[:-1]):
        raise DiffParseError("A missing-newline marker must describe the final line")
    return "".join(output)


def _mismatch(there: list[str], wanted: list[str], start: int) -> str:
    """The first line that a hunk has otherwise than the file."""
    for index, (has, wants) in enumerate(zip(there, wanted, strict=True)):
        if has != wants:
            break
    if has.rstrip("\n") == wants.rstrip("\n"):
        return f"Line {start + index + 1} differs in the newline at the end of the file"
    return (
        f"Line {start + index + 1} is not what the diff says.\n"
        f"file: {shown(cut(has.rstrip(chr(10)), _SHOWN_CHARS))}\n"
        f"diff: {cut(wants.rstrip(chr(10)), _SHOWN_CHARS)}"
    )


def check_edit_guards(file_path: Path, context: Any) -> ToolResult | None:
    """Return the first pre-edit guard failure, if any."""
    if is_not_text(file_path):
        return ToolResult(error=not_text(file_path))
    if context and context.path_guard:
        msg = context.path_guard.check(str(file_path), "write")
        if msg:
            return ToolResult(error=msg)
    return None


def update_edit_read_state(file_path: Path, context: Any) -> None:
    """Update file read state after a successful edit."""
    if context and context.file_read_state:
        mtime_ns = os.stat(file_path).st_mtime_ns
        context.file_read_state.record_read(
            str(file_path), mtime_ns, False, time.time()
        )


class ChangedMeanwhile(Exception):
    """The file is no longer the one that was opened for this edit."""


@dataclass(frozen=True)
class OpenedFile:
    """The text of a file as an edit found it."""

    path: Path
    text: str
    form: TextForm
    mark: tuple[int, int | str]


def open_to_edit(file_path: Path) -> OpenedFile:
    """Read the file for an edit (blocking)."""
    mark = file_mark(file_path)
    text, form = read_form(file_path)
    return OpenedFile(file_path, text, form, mark)


async def write_edited(opened: OpenedFile, text: str, context: Any) -> dict[str, Any]:
    """Write ``text`` in the place of what was ``opened``, in the form of the file.

    Returns what that changes. The file counts as read when the creature knew it before.

    A call stopped in here has not touched the file: nothing is awaited from the
    write on, so a written file always comes with its change.
    """
    file_path = opened.path
    data = opened.form.to_bytes(text)
    change = await asyncio.to_thread(text_change, file_path, opened.text, text)
    await asyncio.to_thread(wait_until_free, file_path)
    if refusal := check_edit_guards(file_path, context):
        raise ChangedMeanwhile(refusal.error)
    if file_mark(file_path) != opened.mark:
        raise ChangedMeanwhile(
            f"Cannot write to '{file_path}': file was modified since last read. "
            "Something else changed it during this call, and nothing of the edit was "
            "written. Read it again, or try the same edit once more."
        )
    reads = context.file_read_state if context else None
    known = check_read_before_write(reads, str(file_path)) is None
    with open(file_path, "wb") as f:
        f.write(data)
    if known:
        update_edit_read_state(file_path, context)
    return change


def brief_diff(original: str, new_content: str) -> str:
    """The changed places with their line numbers, long ones shortened."""
    before, after = shown(original).split("\n"), shown(new_content).split("\n")
    if before[-1] == after[-1] == "":
        before, after = before[:-1], after[:-1]
    rows: list[str] = []
    run: list[str] = []
    for line in [*unified_diff(before, after, lineterm="", n=1)][2:] + [""]:
        if run and line[:1] != run[0][0]:
            rows += _shortened(run)
            run = []
        if line[:1] in ("-", "+"):
            run.append(line)
        elif line:
            rows.append(cut(line, _SHOWN_CHARS))
    if len(rows) > MAX_RESULT_DIFF_LINES:
        more = len(rows) - MAX_RESULT_DIFF_LINES
        rows = [*rows[:MAX_RESULT_DIFF_LINES], f"... {more} more lines"]
    return "\n".join(rows)


def _shortened(run: list[str]) -> list[str]:
    left = len(run) - _RUN_START - 1
    if len(run) > _WHOLE_RUN:
        what = "removed" if run[0][0] == "-" else "added"
        run = [*run[:_RUN_START], f"... {left} more lines {what}", run[-1]]
    return [cut(line, _SHOWN_CHARS) for line in run]


@register_builtin("edit")
class EditTool(BaseTool):
    """Edit one file through exact replacement or standard unified diffs."""

    works = "there"
    needs_context = True
    path_arguments = {"path": "write"}
    # An answer may change a file and then use it: its calls keep their order.
    is_concurrency_safe = False

    @property
    def tool_name(self) -> str:
        return "edit"

    @property
    def description(self) -> str:
        return (
            "Edit one file by unified diff or one search/replace. Use it to apply a "
            "patch or a single change. Not for several edits - use multi_edit."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        """Select and execute the edit mode encoded by the arguments."""
        context = kwargs.get("context")
        path = args.get("path", "")

        if not path:
            return ToolResult(
                error="No path provided. The edit tool supports two modes:\n\n"
                "1. Unified diff: path + diff\n"
                "2. Search/replace: path + old + new\n"
            )

        has_diff = bool(args.get("diff"))
        # Some models send every argument, the unused ones empty.
        has_old = "old" in args and not (has_diff and not args["old"])

        if has_old and "new" not in args:
            return ToolResult(
                error="Nothing was changed: `new` is missing. Give the text to put in "
                'place of `old`, or "" to delete it.'
            )
        if has_old:
            return await self._execute_search_replace(path, args, context)
        if has_diff:
            return await self._execute_unified_diff(path, args, context)

        return ToolResult(
            error="Missing edit content. Provide either:\n"
            "- diff: unified diff content, OR\n"
            "- old + new: search/replace"
        )

    def _check_guards(self, file_path: Path, context: Any) -> ToolResult | None:
        return check_edit_guards(file_path, context)

    async def _execute_search_replace(
        self, path: str, args: dict[str, Any], context: Any
    ) -> ToolResult:
        """Search/replace mode: find old in file, replace with new."""
        old = plain_lines(args.get("old", ""))
        new = plain_lines(args.get("new", ""))
        replace_all = args.get("replace_all", False)

        if not old:
            return ToolResult(error="old is empty. Provide the exact text to find.")

        file_path = resolve_tool_path(path, context)

        guard = self._check_guards(file_path, context)
        if guard:
            return guard

        if not file_path.exists():
            return ToolResult(error=await file_not_found(path, file_path, context))
        if not file_path.is_file():
            return ToolResult(error=f"Not a file: {path}")

        try:
            opened = await asyncio.to_thread(open_to_edit, file_path)
            original = opened.text

            count = original.count(old)
            if count == 0:
                return ToolResult(
                    error=await asyncio.to_thread(not_there, original, old)
                )

            if count > 1 and not replace_all:
                return ToolResult(
                    error=f"old is in the file {count} times (lines "
                    f"{lines_with(original, old)}). Add lines around it so that it fits "
                    "one place, or set replace_all=true."
                )

            if replace_all:
                new_content = original.replace(old, new)
            else:
                new_content = original.replace(old, new, 1)

            if new_content == original:
                return ToolResult(
                    output="No changes made (old equals new)",
                    exit_code=0,
                )

            change = await write_edited(opened, new_content, context)

            replaced = count if replace_all else 1
            logger.debug(
                "File edited (search/replace)",
                file_path=str(file_path),
                replacements=replaced,
            )

            return ToolResult(
                output=(
                    f"Edited {file_path}\n  {replaced} replacement(s) made"
                    f"{package_note(file_path)}"
                ),
                exit_code=0,
                metadata={"change": change},
            )

        except OSError as e:
            return ToolResult(error=refused(path, e))
        except Exception as e:
            logger.error("Edit (search/replace) failed", error=str(e))
            return ToolResult(error=str(e))

    async def _execute_unified_diff(
        self, path: str, args: dict[str, Any], context: Any
    ) -> ToolResult:
        """Unified diff mode: apply hunks from a standard diff."""
        diff = args.get("diff", "")

        file_path = resolve_tool_path(path, context)

        guard = self._check_guards(file_path, context)
        if guard:
            return guard

        if not file_path.exists():
            return ToolResult(error=await file_not_found(path, file_path, context))

        if not file_path.is_file():
            return ToolResult(error=f"Not a file: {path}")

        try:
            opened = await asyncio.to_thread(open_to_edit, file_path)
            original = opened.text

            try:
                hunks = parse_unified_diff(plain_lines(diff))
            except DiffParseError as e:
                return ToolResult(
                    error=f"Invalid diff format: {e}\n\n"
                    "Unified diff format:\n"
                    "@@ -10,3 +10,4 @@\n"
                    " context line (starts with space)\n"
                    "-line to remove (starts with minus)\n"
                    "+line to add (starts with plus)\n"
                    "+another new line\n\n"
                    "IMPORTANT:\n"
                    "- @@ -N,M +N,M @@ is the hunk header (line numbers)\n"
                    "- Lines starting with space = context (unchanged)\n"
                    "- Lines starting with - = removed\n"
                    "- Lines starting with + = added"
                )

            try:
                new_content = apply_hunks(original, hunks)
            except DiffParseError as e:
                return ToolResult(
                    error=f"The diff does not fit, nothing was changed. {e}\n\n"
                    "Its line numbers and its old lines must be those of the file now: "
                    "read that part again, or use old and new instead."
                )

            if new_content == original:
                return ToolResult(
                    output="No changes made (diff produced identical content)",
                    exit_code=0,
                )

            change = await write_edited(opened, new_content, context)

            added = sum(1 for h in hunks for l in h.lines if l.startswith("+"))
            removed = sum(1 for h in hunks for l in h.lines if l.startswith("-"))

            logger.debug(
                "File edited",
                file_path=str(file_path),
                hunks=len(hunks),
                added=added,
                removed=removed,
            )

            return ToolResult(
                output=(
                    f"Edited {file_path}\n"
                    f"  {len(hunks)} hunk(s) applied\n"
                    f"  +{added} -{removed} lines{package_note(file_path)}"
                ),
                exit_code=0,
                metadata={"change": change},
            )

        except OSError as e:
            return ToolResult(error=refused(path, e))
        except Exception as e:
            logger.error("Edit failed", error=str(e))
            return ToolResult(error=str(e))
