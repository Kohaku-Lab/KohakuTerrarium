"""Read and message sub-agent conversations through their owning service."""

from typing import Any

from kohakuterrarium.studio.node import operations
from kohakuterrarium.terrarium.service.service import TerrariumService

operations.load()


async def read_subagent_conversation_async(
    service: TerrariumService,
    session_id: str,
    creature_id: str,
    *,
    job_id: str | None = None,
    name: str | None = None,
    run: int | None = None,
) -> dict[str, Any]:
    """Read a worker-owned child while retaining the requested session identity."""
    result = await service.node_call(
        "creatures.read_subagent",
        {"creature_id": creature_id, "job_id": job_id, "name": name, "run": run},
        creature=creature_id,
    )
    return {**result, "session_id": session_id, "creature_id": creature_id}


async def send_to_subagent(
    service: TerrariumService,
    session_id: str,
    creature_id: str,
    name: str,
    content: str,
    *,
    job_id: str | None = None,
) -> dict[str, Any]:
    """Message a running child or continue a user-side thread on its worker."""
    return await service.node_call(
        "creatures.message_subagent",
        {
            "creature_id": creature_id,
            "name": name,
            "content": content,
            "job_id": job_id,
        },
        creature=creature_id,
    )
