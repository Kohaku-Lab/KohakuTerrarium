"""Serialize live runtime graphs for the graph editor.

Snapshots contain backend topology, creatures, shared channels, and output
wiring. Frontend layout remains separate UI state and is never inferred or
persisted here.
"""

from fastapi import Depends

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routing import Router
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


@router.get("/graph")
async def runtime_graph_snapshot(
    service: TerrariumService = Depends(get_service),
):
    """Return normalized live graphs from all services.

    Multi-node services merge per-node snapshots and annotate each graph with
    its node. Graph IDs are globally unique, so no additional namespacing is
    required.
    """
    return await service.runtime_graph_snapshot()
