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
) -> dict[str, Any]:
    """Install a package on ``node``; the answer for the page, with its name there."""
    body = {"source": source, "name": name, "editable": editable}
    answer = await ask_catalog(service, node, "install", body, INSTALL_SECONDS)
    return package_answer(str(answer.get("installed") or ""), answer)


def package_answer(name: str, told: dict[str, Any]) -> dict[str, Any]:
    """What the page gets for the package ``name``, of what a machine ``told`` about it.

    ``complete`` is false while Python libraries are missing.
    """
    return {
        "status": "installed",
        "name": name,
        "complete": told.get("complete", True),
        "notes": told.get("notes") or [],
    }


__all__ = [
    "HOST_NODE",
    "INSTALL_SECONDS",
    "ask_catalog",
    "install_there",
    "package_answer",
]
