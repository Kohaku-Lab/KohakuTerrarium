"""Maintain cached status for remote creatures in session metadata.

Name, model, LLM, running, privilege, and running token-usage fields let Studio render
remote sessions during brief worker outages. ``rejoined`` reads the workers again;
model switches can update the cache eagerly.
"""

from typing import TYPE_CHECKING, Any

from kohakuterrarium.terrarium.multi_node.names import graph_homes
from kohakuterrarium.terrarium.multi_node.record import record_of

if TYPE_CHECKING:
    from kohakuterrarium.terrarium import TerrariumService


def own_name(meta: dict[str, Any]) -> str:
    """The name its machine knows the creature of ``meta`` by.

    ``meta["name"]`` is the session's name, which a user may have changed.
    """
    return str(meta.get("creature_name") or meta.get("name") or "")


def is_away(service: "TerrariumService", meta: dict[str, Any]) -> bool:
    """Whether the machine that runs the session of ``meta`` is not connected.

    The record stays for the machine's return; until then the session is not
    among the active ones.
    """
    connected_nodes = getattr(service, "connected_nodes", None)
    if not meta.get("on_node") or not callable(connected_nodes):
        return False
    return meta["on_node"] not in connected_nodes()


def is_missing(
    service: "TerrariumService", session_id: str, meta: dict[str, Any]
) -> bool:
    """Whether the session of ``meta`` does not run now, as part of a team that does.

    Its machine is away, or is there again and did not say yet what it runs, or just
    brings it back.
    """
    place = (str(meta.get("on_node") or ""), session_id)
    record = record_of(service)
    if is_away(service, meta) or place[0] in record.left:
        return True
    return record.is_expected(place) and session_id not in graph_homes(service)


def missing_error(
    service: "TerrariumService", session_id: str, meta: dict[str, Any]
) -> KeyError:
    """What a caller hears about the session of ``meta`` that ``is_missing``."""
    if is_away(service, meta):
        return KeyError(f"machine {meta['on_node']!r} is not connected")
    return KeyError(f"session {session_id!r} does not run on {meta['on_node']!r} now")


def update_remote_creature_model_meta(
    meta_registry: dict[str, dict[str, Any]],
    creature_id: str,
    *,
    model: str = "",
    llm_name: str = "",
) -> None:
    """Cache a remote creature's model choice after a successful switch."""
    if not creature_id:
        return
    for meta in meta_registry.values():
        if meta.get("creature_id") != creature_id:
            continue
        if model:
            meta["model"] = str(model)
        if llm_name:
            meta["llm_name"] = str(llm_name)


def take_status(meta: dict[str, Any], info: Any) -> None:
    """Update the cached status of a session with what its worker says of a creature.

    An empty model never replaces the one that is known: the user's choice may not
    have reached the worker yet.
    """
    meta["creature_name"] = str(getattr(info, "name", "") or own_name(meta))
    if model := str(getattr(info, "model", "") or ""):
        meta["model"] = model
    if llm_name := str(getattr(info, "llm_name", "") or ""):
        meta["llm_name"] = llm_name
    meta["running"] = bool(getattr(info, "is_running", meta.get("running", True)))
    meta["is_privileged"] = bool(
        getattr(info, "is_privileged", meta.get("is_privileged", False))
    )
    copy_capabilities_meta(meta, info)
    copy_usage_meta(meta, info)


def copy_capabilities_meta(meta: dict[str, Any], info: Any) -> None:
    """Cache a remote creature's ``capabilities`` flags if it declares any.

    Older workers omit the field entirely; absence leaves the cached entry
    untouched (readers treat a missing key as "fully capable").
    """
    caps = getattr(info, "capabilities", None)
    if isinstance(caps, dict) and caps:
        meta["capabilities"] = {str(k): bool(v) for k, v in caps.items()}


def copy_usage_meta(meta: dict[str, Any], info: Any) -> None:
    """Cache a remote creature's running ``token_usage`` / ``context_tokens``."""
    usage = getattr(info, "token_usage", None)
    if isinstance(usage, dict) and usage:
        meta["token_usage"] = dict(usage)
        meta["context_tokens"] = int(getattr(info, "context_tokens", 0) or 0)
