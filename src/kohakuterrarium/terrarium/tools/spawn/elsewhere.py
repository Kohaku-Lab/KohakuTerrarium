"""``group_add_node`` on another machine: the order that the host carries out."""

import asyncio
import re
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory.bundle import name_of_files, wire_files
from kohakuterrarium.modules.tool.base import ToolResult
from kohakuterrarium.packages.resolve import package_ref, resolve_any_path
from kohakuterrarium.terrarium.child_model import (
    caller_model,
    model_payload,
    resolve_spawn_model,
    spawn_llm_args,
)
from kohakuterrarium.terrarium.recipe.carried import carried_creature
from kohakuterrarium.terrarium.tools.across import HOST_SILENT
from kohakuterrarium.terrarium.tools.common import err, ok
from kohakuterrarium.terrarium.tools.context import GroupContext
from kohakuterrarium.terrarium.tools.deliver import explained
from kohakuterrarium.terrarium.tools.inherit import (
    child_workspace_refusal,
    kept_by_hand,
    passed_on,
    runs_plugin,
)
from kohakuterrarium.terrarium.tools.spawn.at_place import place_refusal

MODEL_STAYS = (
    "Your model has no name in the settings, so it cannot be used on another machine. "
    "This creature uses the default model there. Pass llm to name another one."
)


@dataclass(frozen=True)
class SpawnAsked:
    """The arguments of ``group_add_node``."""

    # Empty when it is a bud of the creature ``bud_of``.
    config_path: str
    name: str = ""
    task: str = ""
    channels: list[str] = field(default_factory=list)
    spawn_limit: int | None = None
    llm: str | None = None
    pwd: str = ""
    machine: str = ""
    bud_of: str = ""


async def spawn_elsewhere(
    gctx: GroupContext, asked: SpawnAsked, link: Any
) -> ToolResult:
    """Have the host start the creature on ``asked.machine``."""
    refusal = _pwd_refusal(gctx, asked.pwd)
    if refusal:
        return err(refusal)
    try:
        loaded = await asyncio.to_thread(load_agent_config, asked.config_path)
        if refused := await asyncio.to_thread(place_refusal, gctx, loaded):
            return err(f"cannot spawn {asked.config_path!r}: {refused}")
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
        "by_hand": kept_by_hand(gctx.caller.agent),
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
    carried = carried_creature(start)
    files = wire_files(carried.files)
    folder = start if start.is_dir() else start.parent
    return {
        "files": files,
        "folder": name_of_files(folder.name, files),
        "path": carried.path,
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
