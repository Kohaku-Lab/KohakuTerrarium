"""Meta routes — health + version for studio backend."""

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _pkg_version

from fastapi import Depends, Request

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routing import Router
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


STUDIO_VERSION = "0.1.0"


def _core_version() -> str:
    """Return the installed core version when package metadata is available."""
    try:
        return _pkg_version("kohakuterrarium")
    except PackageNotFoundError:
        return "unknown"


@router.get("/health")
async def health() -> dict:
    """Liveness probe."""
    return {"ok": True}


@router.get("/version")
async def version(
    request: Request, service: TerrariumService = Depends(get_service)
) -> dict:
    """Component versions, whether workers may connect, and how many machines there are."""
    return {
        "studio": STUDIO_VERSION,
        "core": _core_version(),
        "mode": getattr(request.app.state, "lab_mode", "standalone"),
        "node_count": 1 + len(getattr(service, "connected_nodes", tuple)()),
    }
