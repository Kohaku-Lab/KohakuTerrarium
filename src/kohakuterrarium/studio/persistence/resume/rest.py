"""Get the last of a saved session from the machine that ran it."""

from pathlib import Path
from typing import Any

from kohakuterrarium.laboratory._internal.app.heard import while_heard
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.terrarium.multi_node.record import HOST_NODE
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How long a machine has to send what is missing here.
REST_SECONDS = 60.0


async def wait_for_the_rest(
    service: Any, path: Path, within: float = REST_SECONDS
) -> None:
    """Return once the copy at ``path`` has every record of the machine it came from.

    A machine that is away, or does not finish ``within`` these seconds, is not waited
    for: the session is what is here.
    """
    mirror = getattr(service, "mirror", None)
    if mirror is None:
        return
    session_id = normalize_session_stem(path)
    node = mirror.owner_of(session_id)
    if node in ("", HOST_NODE) or node not in service.connected_nodes():
        return
    asking = service.node_call(
        "sessions.records_sent",
        {"session_id": session_id},
        node=node,
        timeout=within,
    )
    try:
        await while_heard(service.host, node, asking)
    except Exception as exc:  # noqa: BLE001 - the session goes on without it
        logger.warning(
            "the last records of a session may be missing",
            session_id=session_id,
            node=node,
            error=str(exc),
        )


__all__ = ["REST_SECONDS", "wait_for_the_rest"]
