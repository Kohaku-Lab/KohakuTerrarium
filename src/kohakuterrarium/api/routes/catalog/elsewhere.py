"""Ask the machine that is to run a creature for its catalog, or to install a package."""

from typing import Any

from fastapi import HTTPException

HOST_NODE = "_host"
# An install gets the Python packages of the package too.
INSTALL_SECONDS = 1800.0

_STATUS = {"not_found": 404, "denied": 403, "invalid": 400}


async def ask_catalog(
    service: Any, node: str, kind: str, body: dict[str, Any], timeout: float
) -> dict[str, Any]:
    """The answer of the catalog of ``node``, a connected machine of the caller."""
    host = getattr(service, "host", None)
    nodes = service.connected_nodes() if hasattr(service, "connected_nodes") else ()
    if host is None or node not in nodes:
        raise HTTPException(404, f"Node {node!r} is not connected")
    try:
        answer = await host.request(
            to_node=node,
            namespace="studio.catalog",
            type=kind,
            body=body,
            timeout=timeout,
        )
    except Exception as exc:
        raise HTTPException(502, f"No answer from {node}: {exc}") from exc
    if not isinstance(answer, dict):
        raise HTTPException(502, f"No answer from {node}: Invalid catalog response")
    if error := answer.get("error"):
        said = error if isinstance(error, dict) else {"message": str(error)}
        status = _STATUS.get(str(said.get("kind")), 502)
        raise HTTPException(status, f"{node}: {said.get('message') or 'failed'}")
    return answer


async def install_there(
    service: Any, node: str, source: str, name: str | None, editable: bool = False
) -> str:
    """Install a package on ``node``; its name there."""
    body = {"source": source, "name": name, "editable": editable}
    answer = await ask_catalog(service, node, "install", body, INSTALL_SECONDS)
    return str(answer.get("installed") or "")


__all__ = ["HOST_NODE", "INSTALL_SECONDS", "ask_catalog", "install_there"]
