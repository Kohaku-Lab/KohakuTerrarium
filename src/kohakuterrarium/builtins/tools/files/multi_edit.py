"""Atomic or policy-driven multi-edit tool for ordered search/replace edits."""

import asyncio
from typing import Any

from kohakuterrarium.builtins.tools.files.edit import (
    brief_diff,
    check_edit_guards,
    write_edited,
)
from kohakuterrarium.builtins.tools.files.missing import file_not_found, refused
from kohakuterrarium.builtins.tools.files.packaged import package_note
from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolResult,
    resolve_tool_path,
)
from kohakuterrarium.utils.file.listing import shown_path
from kohakuterrarium.utils.file.text.closest import lines_with, not_there
from kohakuterrarium.utils.file.text.form import plain_lines, read_form
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class MultiEditFailure(Exception):
    def __init__(self, index: int, reason: str):
        self.index = index
        self.reason = reason
        super().__init__(reason)


def _normalize_mode(strict: bool, best_effort: bool) -> str:
    if strict and best_effort:
        raise ValueError("best_effort=true cannot be used together with strict=true")
    if best_effort:
        return "best_effort"
    if strict:
        return "strict"
    return "partial"


def _validate_edits(edits: Any) -> list[dict[str, Any]]:
    if not isinstance(edits, list) or not edits:
        raise ValueError("edits must be a non-empty array")

    normalized: list[dict[str, Any]] = []
    for i, edit in enumerate(edits):
        if not isinstance(edit, dict):
            raise ValueError(f"edit[{i}] must be an object")
        if "old" not in edit:
            raise ValueError(f"edit[{i}] is missing required field: old")
        if "new" not in edit:
            raise ValueError(f"edit[{i}] is missing required field: new")
        old = edit["old"]
        new = edit["new"]
        replace_all = edit.get("replace_all", False)
        if not isinstance(old, str):
            raise ValueError(f"edit[{i}].old must be a string")
        if not isinstance(new, str):
            raise ValueError(f"edit[{i}].new must be a string")
        if old == "":
            raise ValueError(f"edit[{i}].old must not be empty")
        if not isinstance(replace_all, bool):
            raise ValueError(f"edit[{i}].replace_all must be a boolean")
        normalized.append(
            {
                "old": plain_lines(old),
                "new": plain_lines(new),
                "replace_all": replace_all,
            }
        )
    return normalized


def _apply_single_edit(
    content: str, original: str, edit: dict[str, Any], index: int
) -> tuple[str, str]:
    """The text after one edit, and what is worth saying about it."""
    old = edit["old"]
    new = edit["new"]
    replace_all = edit["replace_all"]

    count = content.count(old)
    if count == 0:
        if old in original:
            reason = "old was in the file until an edit before this one changed it."
            raise MultiEditFailure(index, reason)
        raise MultiEditFailure(index, not_there(content, old))
    if count > 1 and not replace_all:
        raise MultiEditFailure(
            index,
            f"old is there {count} times (lines {lines_with(content, old)}). Add lines "
            "around it so that it fits one place, or set replace_all=true.",
        )

    updated = content.replace(old, new) if replace_all else content.replace(old, new, 1)
    if old == new:
        return updated, "no change (old equals new)"
    return updated, f"{count} replacements" if count > 1 else ""


def _answer(path: str, notes: list[str], original: str, final: str) -> str:
    """What the model reads: remarks on single edits, then the changed places."""
    head = f"Edited {path}" if final != original else f"No changes made to {path}"
    diff = brief_diff(original, final)
    return "\n".join([head, *notes, *(["", diff] if diff else [])])


@register_builtin("multi_edit")
class MultiEditTool(BaseTool):
    """Apply multiple ordered search/replace edits to a single file."""

    works = "there"
    needs_context = True
    path_arguments = {"path": "write"}
    # An answer may change a file and then use it: its calls keep their order.
    is_concurrency_safe = False

    @property
    def tool_name(self) -> str:
        return "multi_edit"

    @property
    def description(self) -> str:
        return (
            "Apply ordered exact search/replace edits to one file. Use it to change a "
            "file in one or more places. Not for whole-file rewrites - use write."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        context = kwargs.get("context")
        path = args.get("path", "")
        if not path:
            return ToolResult(error="path is required")

        strict = args.get("strict", True)
        best_effort = args.get("best_effort", False)
        if not isinstance(strict, bool):
            return ToolResult(error="strict must be a boolean")
        if not isinstance(best_effort, bool):
            return ToolResult(error="best_effort must be a boolean")

        try:
            mode = _normalize_mode(strict, best_effort)
            edits = _validate_edits(args.get("edits"))
        except ValueError as e:
            return ToolResult(error=str(e))

        file_path = resolve_tool_path(path, context)
        guard = check_edit_guards(file_path, context)
        if guard:
            return guard

        if not file_path.exists():
            return ToolResult(error=await file_not_found(path, file_path, context))
        if not file_path.is_file():
            return ToolResult(error=f"Not a file: {path}")

        try:
            original, form = await asyncio.to_thread(read_form, file_path)

            current = original
            notes: list[str] = []
            failed: list[str] = []
            for i, edit in enumerate(edits):
                try:
                    current, note = await asyncio.to_thread(
                        _apply_single_edit, current, original, edit, i
                    )
                except MultiEditFailure as e:
                    failed.append(f"edit[{i}]: {e.reason}")
                    if mode != "partial":
                        # Of a strict call every edit that fails is named at once.
                        continue
                    if i + 1 < len(edits):
                        failed.append(
                            f"The {len(edits) - i - 1} after it were not tried."
                        )
                    break
                if note:
                    notes.append(f"edit[{i}]: {note}")

            if failed and mode == "strict":
                return ToolResult(error="\n".join(["Nothing was changed.", *failed]))

            file_changed = current != original
            metadata = {}
            if file_changed:
                change = await write_edited(file_path, original, current, form, context)
                metadata["change"] = change

            folder = context.working_dir if context else None
            output = _answer(shown_path(file_path, folder), notes, original, current)
            if file_changed:
                output += package_note(file_path)

            if failed:
                return ToolResult(
                    output=output,
                    error="Not all edits were made.\n" + "\n".join(failed),
                    metadata=metadata,
                )

            logger.debug(
                "File multi-edited",
                file_path=str(file_path),
                mode=mode,
                edits=len(edits),
                changed=file_changed,
            )
            return ToolResult(output=output, exit_code=0, metadata=metadata)

        except OSError as e:
            return ToolResult(error=refused(path, e))
        except Exception as e:
            logger.error("Multi-edit failed", error=str(e))
            return ToolResult(error=str(e))
