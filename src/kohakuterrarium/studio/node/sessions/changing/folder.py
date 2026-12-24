"""Change the folder creatures of a running session work in."""

from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.terrarium.service.node.registry import node_op


@node_op("sessions.set_folder")
async def set_folder(
    service: Any, *, creature_id: str, pwd: str, with_unused: bool = False
) -> dict[str, Any]:
    """Let a creature work in ``pwd``; all of them move, or none.

    ``with_unused`` takes along the creatures of its session that share its folder
    and whose conversation is still empty. Returns the folder and who moved.
    """
    engine = service.engine
    try:
        chosen = engine.get_creature(creature_id)
    except KeyError:
        raise NotFoundError(f"creature {creature_id!r} not found") from None
    before = chosen.agent.workspace.get()
    members = [
        engine.get_creature(cid)
        for cid in engine.get_graph(chosen.graph_id).creature_ids
    ]
    going = [chosen]
    if with_unused:
        going += [
            other
            for other in members
            if other is not chosen
            and hasattr(other.agent, "workspace")
            and other.agent.workspace.get() == before
            and not _has_worked(other)
        ]
    moved = []
    try:
        for creature in going:
            applied = await service.set_working_dir(creature.creature_id, pwd)
            moved.append(creature)
    except Exception:
        for creature in moved:
            await service.set_working_dir(creature.creature_id, before)
        raise
    known = meta_for(engine).get(chosen.graph_id)
    if known is not None and len(moved) == len(members):
        # who joins later starts in the folder of the session
        known["pwd"] = applied
    return {"pwd": applied, "creatures": [creature.name for creature in moved]}


def _has_worked(creature: Any) -> bool:
    messages = creature.agent.controller.conversation.get_messages()
    return any(message.role == "user" for message in messages)
