"""``group_add_node`` on another machine: the order that the host carries out."""

import asyncio
import hashlib
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.load import config_folders, load_agent_config
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory.bundle import read_folder, wire_files
from kohakuterrarium.modules.tool.base import ToolResult
from kohakuterrarium.packages.resolve import package_ref, resolve_any_path
from kohakuterrarium.terrarium.child_model import (
    caller_model,
    model_payload,
    resolve_spawn_model,
    spawn_llm_args,
)
from kohakuterrarium.terrarium.tools.across import HOST_SILENT
from kohakuterrarium.terrarium.tools.common import err, ok
from kohakuterrarium.terrarium.tools.context import GroupContext
from kohakuterrarium.terrarium.tools.deliver import explained
from kohakuterrarium.terrarium.tools.inherit import (
    child_workspace_refusal,
    passed_on,
    runs_plugin,
)
from kohakuterrarium.utils.limits import require_open

MODEL_STAYS = (
    "Your model has no name in the settings, so it cannot be used on another machine. "
    "This creature uses the default model there. Pass llm to name another one."
)


@dataclass(frozen=True)
class SpawnAsked:
    """The arguments of ``group_add_node``."""

    config_path: str
    name: str = ""
    task: str = ""
    channels: list[str] = field(default_factory=list)
    spawn_limit: int | None = None
    llm: str | None = None
    pwd: str = ""
    machine: str = ""


async def spawn_elsewhere(
    gctx: GroupContext, asked: SpawnAsked, link: Any
) -> ToolResult:
    """Have the host start the creature on ``asked.machine``."""
    refusal = _pwd_refusal(gctx, asked.pwd)
    if refusal:
        return err(refusal)
    try:
        loaded = await asyncio.to_thread(load_agent_config, asked.config_path)
        config = await asyncio.to_thread(packed_config, asked.config_path)
    except Exception as exc:
        return err(f"failed to spawn creature from {asked.config_path!r}: {exc}")
    model = caller_model(gctx.caller.agent)
    choice = resolve_spawn_model(
        loaded,
        asked.llm,
        model.selector,
        child_models=gctx.caller.agent.config.child_models,
    )
    args = spawn_llm_args(choice, model.selector)
    order = {
        "name": asked.name or loaded.name,
        "task": explained(gctx.caller, asked.task, machine=link.machine),
        "channels": asked.channels,
        "spawn_limit": asked.spawn_limit,
        "pwd": asked.pwd or None,
        "config": config,
        # False: neither the config nor the caller names a model to use there.
        "own_model": choice.source == "config" or bool(args["llm"]),
        **args,
        "plugins": _plugins_for(gctx.caller.agent, loaded, asked.pwd),
    }
    if files := config.pop("files", None):
        failed = await link.send_folder(
            gctx.caller, asked.machine, config["folder"], files
        )
        if failed:
            return err(failed)
    done = await link.spawn(gctx.caller, asked.machine, order)
    if done is None:
        return err(HOST_SILENT)
    if "refused" in done:
        return err(done["refused"])
    told = {**done, **model_payload(choice)}
    if model.live is not None and choice.source == "default_model":
        told["note"] = MODEL_STAYS
    return ok(told)


def packed_config(config_path: str) -> dict[str, Any]:
    """What another machine needs to build from a config.

    ``ref`` for one in an installed package. Otherwise ``files`` of its folder and of
    the folders it builds on, ``path`` in them, and a ``folder`` name that is new
    whenever a file changed.
    """
    start = resolve_any_path(config_path).resolve()
    ref = package_ref(start)
    # Without a name it is the project of this machine alone.
    if ref is not None and ref.partition("/")[0] != "@":
        return {"ref": ref}
    folders = config_folders(start) or [start if start.is_dir() else start.parent]
    root = Path(os.path.commonpath(folders))
    if len(folders) > 1:
        # ``creatures/<name>`` is looked up from the folder above ``creatures``.
        root = root.parent
    found: dict[str, bytes] = {}
    for folder in folders:
        require_open(folder)
        for rel, data in read_folder(folder).items():
            require_open(folder / rel)
            found[(folder / rel).relative_to(root).as_posix()] = data
    files = wire_files(found)
    marks = "\n".join(f"{rel} {files[rel][0]}" for rel in sorted(files))
    name = re.sub(r"[^A-Za-z0-9_-]+", "-", folders[0].name).strip("-") or "creature"
    path = start.relative_to(root).as_posix()
    return {
        "files": files,
        "folder": f"{name}-{hashlib.sha256(marks.encode()).hexdigest()[:12]}",
        "path": "" if path == "." else path,
    }


def _pwd_refusal(gctx: GroupContext, pwd: str) -> str:
    """Why the child may not work in ``pwd``; its machine judges account folders."""
    if not pwd:
        return ""
    if pwd.startswith("~") or not _is_absolute_anywhere(pwd):
        return "pwd on another machine must be an absolute path there"
    refusal = child_workspace_refusal(gctx.caller.agent, pwd, elsewhere=True)
    return f"cannot spawn a creature in {pwd!r}: {refusal}" if refusal else ""


def _is_absolute_anywhere(path: str) -> bool:
    return path.startswith(("/", "\\\\")) or bool(re.match(r"[A-Za-z]:[\\/]", path))


def _plugins_for(agent: Any, config: AgentConfig, pwd: str) -> dict[str, Any]:
    """The options each plugin of the caller passes on to a child with ``config``."""
    options = passed_on(agent, config, pwd, lambda name: runs_plugin(config, name))
    return dict(options)


__all__ = ["SpawnAsked", "packed_config", "spawn_elsewhere"]
