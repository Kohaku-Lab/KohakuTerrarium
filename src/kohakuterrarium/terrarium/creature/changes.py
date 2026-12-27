"""What changed in a creature's working tree, read off the event loop."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from typing import Any

from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.terrarium.creature.ops import agent_working_dir
from kohakuterrarium.utils.deferred import deferred

file_diff = deferred("kohakuterrarium.utils.gitview:file_diff")
list_changes = deferred("kohakuterrarium.utils.gitview:list_changes")

_THERE = "kohakuterrarium.hypha.there.git"
# Requests beyond this many wait, so slow repositories cannot use up other pools.
_POOL = ThreadPoolExecutor(max_workers=3, thread_name_prefix="kt-gitview")


async def agent_workspace_changes(agent: Any, root: str | None = None) -> dict:
    """List the files that differ from the last commit of the agent's repository."""
    if hands := hands_of(agent):
        return await hands.ask(
            f"{_THERE}:changes", folder=hands.place.folder, root=root
        )
    work = partial(list_changes, agent_working_dir(agent), root)
    return await asyncio.get_running_loop().run_in_executor(_POOL, work)


async def agent_workspace_diff(
    agent: Any,
    path: str,
    *,
    old_path: str | None = None,
    root: str | None = None,
    context: int = 3,
) -> dict:
    """Return one changed file's hunks from the agent's repository."""
    if hands := hands_of(agent):
        how = {"old_path": old_path, "root": root, "context": context}
        folder = hands.place.folder
        return await hands.ask(f"{_THERE}:file", folder=folder, path=path, **how)
    work = partial(
        file_diff,
        agent_working_dir(agent),
        path,
        old_path=old_path,
        root=root,
        context=context,
    )
    return await asyncio.get_running_loop().run_in_executor(_POOL, work)
