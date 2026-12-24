"""Control live creature turns and jobs through TerrariumService.

Service routing reaches the creature's home node in multi-node deployments.
``session_id`` remains in the signatures for API compatibility, although the
globally unique creature ID determines routing.
"""

from kohakuterrarium.terrarium import TerrariumService
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService


async def interrupt(
    service: "TerrariumService",
    session_id: str,
    creature_id: str,
    *,
    send_now: bool | str = False,
) -> None:
    """Interrupt the creature's current turn; ``send_now`` for waiting messages, or
    for the one of that pending id."""
    await service.interrupt(creature_id, send_now=send_now)


async def start(service: "TerrariumService", session_id: str, creature_id: str) -> None:
    """Start a stopped creature in place."""
    await service.start_creature(creature_id)


async def take_back_stop(service: "TerrariumService", creature_id: str) -> bool:
    """Let a creature run on that its machine, which is away, was to stop later.

    False when no such stop waits.
    """
    several = isinstance(service, MultiNodeTerrariumService)
    return several and await service.group.start(creature_id)


async def stop(
    service: "TerrariumService", session_id: str, creature_id: str
) -> list[dict[str, str]]:
    """Stop a running creature without removing it from its graph.

    Returns its ``name`` and ``machine`` when that is away and stops it later.
    """
    return await service.stop_creature(creature_id) or []


async def list_jobs(
    service: "TerrariumService", session_id: str, creature_id: str
) -> list[dict]:
    """Return the creature's running tool + sub-agent jobs."""
    return await service.list_jobs(creature_id)


async def cancel_job(
    service: "TerrariumService", session_id: str, creature_id: str, job_id: str
) -> bool:
    """Cancel one running tool / sub-agent job.  Returns True on hit."""
    return await service.stop_job(creature_id, job_id)


async def promote_job(
    service: "TerrariumService", session_id: str, creature_id: str, job_id: str
) -> bool:
    """Promote a running direct job to background.  Returns True on hit."""
    return await service.promote_job(creature_id, job_id)


async def job_output(
    service: "TerrariumService",
    session_id: str,
    creature_id: str,
    job_id: str,
    after: int | None = None,
) -> dict | None:
    """What a job has written from byte ``after`` on; None for an unknown job."""
    return await service.job_output(creature_id, job_id, after)
