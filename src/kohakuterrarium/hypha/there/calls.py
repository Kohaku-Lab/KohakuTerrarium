"""One call of a tool of KT, run here with what is here."""

import asyncio
import importlib
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from kohakuterrarium.core.tools.output import cut_error, truncate_text_utf8
from kohakuterrarium.core.tools.whole_output import shown_file
from kohakuterrarium.hypha.there.media import is_media
from kohakuterrarium.hypha.there.output import Followed
from kohakuterrarium.hypha.there.state import CreatureState, alone, creature
from kohakuterrarium.llm.room import Room, enter_room
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    DefaultTimeout,
    ToolConfig,
    ToolContext,
    ToolResult,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.guard import noting_outside_paths
from kohakuterrarium.utils.file.path import coerce_fs_path

make_instance = deferred("kohakuterrarium.core.loader:make_instance")
checks_of = deferred("kohakuterrarium.hypha.there.sandbox:checks_of")

Tell = Callable[..., None]
# What commands left running, by the number KT knows it under.
LEFT: dict[int, Any] = {}


def _tool(
    kind: str,
    config: dict[str, Any],
    default_timeout: bool,
    made_with: dict[str, Any] | None,
) -> Any:
    """The tool as KT has it; ``made_with`` are the options of one from a package."""
    module, _, name = kind.partition(":")
    found = getattr(importlib.import_module(module), name)
    if isinstance(found, BaseTool):
        return make_instance(found, made_with) if made_with else found
    config = {**config, "working_dir": config.get("working_dir")}
    if default_timeout:
        config["timeout"] = DefaultTimeout(config["timeout"])
    if made_with is None:
        return found(ToolConfig(**config))
    tool = make_instance(found, made_with)
    tool.config = ToolConfig(**config)
    return tool


def folder_here(folder: str) -> Path:
    """The folder a creature works in; the home when it named none."""
    return (Path.home() / Path(folder or "~").expanduser()).resolve()


def _context(
    state: CreatureState, folder: Path, call: dict[str, Any], tell: Tell
) -> ToolContext:
    guard = state.guard(str(folder), call.get("guard") or "warn")
    context = ToolContext(
        agent_name=call.get("name") or "",
        session=None,
        working_dir=folder,
        file_read_state=state.reads,
        path_guard=guard,
        open_ended=bool(call.get("open_ended")),
        subagent=call.get("subagent") or "",
        job_id=call.get("job_id") or "",
    )
    context.report_left = partial(_note_left, tell)
    return context


def _note_left(tell: Tell, command: str, programs: Any) -> None:
    number = max(LEFT, default=0) + 1
    LEFT[number] = programs
    tell({"left": number, "command": command})


def left_runs(number: int) -> bool:
    """Whether what a command left still runs."""
    programs = LEFT.get(number)
    return programs is not None and programs.runs()


async def end_left(number: int) -> bool:
    """End what a command left."""
    programs = LEFT.get(number)
    return programs is None or await programs.end()


async def run_tool(tell: Tell, **call: Any) -> dict[str, Any]:
    """Run a tool and tell its result as plain data.

    ``media`` in the answer names a file that KT has to look at itself.
    """
    state = creature(call["who"])
    folder = folder_here(call.get("folder") or "")
    if not folder.is_dir():
        return {"error": f"The folder of this creature is not there: {folder}"}
    if room := call.get("room"):
        enter_room(Room(int(room)))
    default_timeout = bool(call.get("default_timeout"))
    tool = _tool(call["tool"], call["config"], default_timeout, call.get("made_with"))
    context = _context(state, folder, call, tell)
    args = call["args"]
    with noting_outside_paths() as notes:
        try:
            if boxes := call.get("sandbox"):
                args = await checks_of(boxes, context).admit(tool, args, context)
            if call.get("looks_at"):
                path = context.resolve_path(str(args.get(call["looks_at"]) or ""))
                if refused := context.path_guard.check(str(path)):
                    return {"error": refused}
                if await asyncio.to_thread(is_media, path):
                    return {
                        "media": str(path),
                        "size": path.stat().st_size,
                        "notes": notes,
                    }
            writes = [
                context.resolve_path(args[name])
                for name, how in (tool.path_arguments or {}).items()
                if how == "write" and isinstance(args.get(name), str)
            ]
            async with alone(writes), Followed(state, tell) as followed:
                context.report_output_file = followed.follow
                result = await tool.execute(args, context=context)
        except Exception as error:
            if not _is_block(error):
                raise
            return {"blocked": str(error)}
    return _plain(tool, result, int(call["limit"]), state) | {
        "notes": notes,
        "reads": state.news(),
    }


def _is_block(error: Exception) -> bool:
    """Whether a sandbox refused the call; its class comes here only with one."""
    return any(cls.__name__ == "PluginBlockError" for cls in type(error).__mro__)


def _plain(
    tool: Any, result: ToolResult, limit: int, state: CreatureState
) -> dict[str, Any]:
    """A result as data; what is too long for the model stays here, in a file."""
    metadata = dict(result.metadata or {})
    output = result.output
    said = {"exit_code": result.exit_code, "error": result.error}
    if isinstance(output, str):
        whole = metadata.pop("raw_output_path", None)
        output, facts = truncate_text_utf8(
            output, limit, tool_name=tool.tool_name, saved_to=whole
        )
        if facts.get("truncated"):
            state.allow(facts.get("raw_output_path") or "")
            said["cut"] = facts
        elif whole:
            Path(whole).unlink(missing_ok=True)
    else:
        output = [part.to_dict() for part in output]
    if result.error is not None:
        said["error"] = cut_error(result.error, tool)
    return {"output": output, "metadata": metadata, **said}


def resolved(who: str, folder: str, path: str, sandbox: list | None = None) -> str:
    """What ``path`` of a creature is here; raises where a guard or sandbox refuses."""
    base = folder_here(folder)
    named = coerce_fs_path(path).expanduser()
    found = (named if named.is_absolute() else base / named).resolve()
    if refused := creature(who).guard(str(base), "warn").check(str(found)):
        raise PermissionError(refused)
    if sandbox:
        checks_of(sandbox, None, base).reads(found)
    return shown_file(str(found))


__all__ = [
    "end_left",
    "folder_here",
    "left_runs",
    "resolved",
    "run_tool",
]
