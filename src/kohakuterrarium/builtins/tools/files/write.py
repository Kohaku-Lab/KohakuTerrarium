"""Guarded file creation and replacement."""

import asyncio
import os
import secrets
import stat
import time
from codecs import BOM_UTF8
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.tools.files.binary import is_not_text
from kohakuterrarium.builtins.tools.files.missing import other_files, refused
from kohakuterrarium.builtins.tools.files.packaged import package_note
from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolResult,
    resolve_tool_path,
)
from kohakuterrarium.utils.file.atomic import open_to_read, read_all, replace_file
from kohakuterrarium.utils.file.computer import device_name, kept_name
from kohakuterrarium.utils.file.guard import FileReadState, check_read_before_write
from kohakuterrarium.utils.file.text.change import lost_change, split_lines, text_change
from kohakuterrarium.utils.file.text.encoding import Encoding, encoding_of
from kohakuterrarium.utils.file.text.form import CRLF, LF, TextForm, newline_of
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# An older text larger than this is not compared with the new one.
_MAX_COMPARED_BYTES = 4 * 1024 * 1024
_MARK = "\ufeff"


def _change_to(path: Path, content: str) -> dict[str, Any]:
    """What writing ``content`` changes in the file at ``path`` (blocking)."""
    try:
        if path.stat().st_size > _MAX_COMPARED_BYTES:
            return lost_change(path, "size")
        if is_not_text(path):
            return lost_change(path, "text")
        before = encoding_of(path).decode(read_all(path))
    except FileNotFoundError:
        before = None
    except OSError:
        return lost_change(path, "text")
    return text_change(path, before, content)


def _bytes_of(path: Path, content: str) -> tuple[bytes, str]:
    """``content`` as the bytes for ``path``, in the form of the file there (blocking).

    A new file, and content with CRLF of its own, keep the line endings given. The
    second value is what to say when the file changes its encoding.
    """
    encoding, newline = Encoding(), LF
    if path.exists() and not is_not_text(path):
        encoding = encoding_of(path)
        with open_to_read(
            path, encoding=encoding.codec, errors="surrogateescape", newline=LF
        ) as file:
            newline = newline_of(file.readline())
    if content.startswith(_MARK):
        content = content[1:]
        encoding = Encoding(bom=BOM_UTF8) if encoding.usual else encoding
    newline = LF if CRLF in content else newline
    try:
        return TextForm(encoding, newline).to_bytes(content), ""
    except ValueError:
        said = (
            f"\nThe file is UTF-8 now: {encoding.label} does not have all characters."
        )
        return TextForm(newline=newline).to_bytes(content), said


def _replace_unchanged(
    source: Path, target: Path, reads: FileReadState | None
) -> str | None:
    """Put ``source`` in the place of ``target``, or say why not (blocking).

    ``target`` may have changed while ``source`` was written. What is written counts
    as read.
    """
    if refusal := check_read_before_write(reads, str(target)):
        return refusal
    written = source.stat().st_mtime_ns
    replace_file(source, target)
    if reads is not None:
        reads.record_read(str(target), written, False, time.time())
    return None


@register_builtin("write")
class WriteTool(BaseTool):
    """Write complete file content, creating parent directories as needed."""

    works = "there"
    needs_context = True
    path_arguments = {"path": "write"}
    # An answer may change a file and then use it: its calls keep their order.
    is_concurrency_safe = False

    @property
    def tool_name(self) -> str:
        return "write"

    @property
    def description(self) -> str:
        return (
            "Create a file or replace its contents; read an existing file first. Use "
            "it for new files and full rewrites. Not for changing part of a file - use "
            "multi_edit."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        """Write content to file."""
        context = kwargs.get("context")

        path = args.get("path", "")
        content = args.get("content", "")

        if not path:
            return ToolResult(error="No path provided")

        file_path = resolve_tool_path(path, context)

        if context and context.path_guard:
            msg = context.path_guard.check(str(file_path), "write")
            if msg:
                return ToolResult(error=msg)

        if (taken := device_name(path, file_path)) is not None:
            return ToolResult(error=str(taken))

        msg = check_read_before_write(
            context.file_read_state if context else None, str(file_path)
        )
        if msg:
            return ToolResult(error=msg)

        if "content" not in args and file_path.exists():
            return ToolResult(
                error=f"Nothing was written: `content` is missing, and {path} has text. "
                'Give the whole new text, or "" to empty the file.'
            )

        temp_path: Path | None = None
        try:
            file_path.parent.mkdir(parents=True, exist_ok=True)

            exists = file_path.exists()
            before = file_path.stat() if exists else None
            existing_mode = stat.S_IMODE(before.st_mode) if before else None

            data, form_note = await asyncio.to_thread(_bytes_of, file_path, content)
            temp_path = file_path.parent / f".kt-write-{secrets.token_hex(12)}.tmp"
            await asyncio.to_thread(temp_path.write_bytes, data)

            if existing_mode is not None:
                os.chmod(temp_path, existing_mode)
            change = await asyncio.to_thread(
                _change_to, file_path, content.removeprefix(_MARK)
            )
            reads = context.file_read_state if context else None
            refusal = await asyncio.to_thread(
                _replace_unchanged, temp_path, file_path, reads
            )
            if refusal:
                return ToolResult(error=refusal)
            temp_path = None

            action = "Updated" if exists else "Created"
            lines = len(split_lines(content))

            logger.debug(
                "File written",
                file_path=str(file_path),
                action=action.lower(),
                lines=lines,
            )

            had = f"; it had {before.st_size} bytes" if before else ""
            said = f"{action} {file_path} ({lines} lines, {len(data)} bytes{had})"
            said += form_note
            if (kept := kept_name(file_path)) != file_path:
                said += (
                    "\nWindows leaves out a dot or a space at the end of a name: "
                    f"{kept} was written."
                )
            if not exists:
                said += other_files(path, file_path, context)
            return ToolResult(
                output=said + package_note(file_path),
                exit_code=0,
                metadata={"change": change},
            )

        except OSError as e:
            return ToolResult(error=refused(path, e))
        except Exception as e:
            logger.error("Write failed", error=str(e))
            return ToolResult(error=str(e))
        finally:
            if temp_path is not None:
                try:
                    temp_path.unlink()
                except FileNotFoundError:
                    pass
                except OSError as e:
                    logger.warning(
                        "Failed to remove temporary write file",
                        file_path=str(temp_path),
                        error=str(e),
                    )
