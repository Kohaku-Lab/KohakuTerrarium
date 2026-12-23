"""Maintain cached status for remote creatures in session metadata.

Name, model, LLM, running, privilege, and running token-usage fields let Studio render
remote sessions during brief worker outages. Callers provide their runtime-scoped metadata registry;
reads refresh lazily, while model switches can update the cache eagerly.
"""

from typing import TYPE_CHECKING, Any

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


async def refresh_remote_creature_meta(
    meta_registry: dict[str, dict[str, Any]],
    service: "TerrariumService",
    session_id: str,
    *,
    cluster_members: list[str] | None = None,
) -> None:
    """Refresh cached worker status for a session and its cluster members.

    ``cluster_members`` is the list of sids belonging to ``session_id``'s
    cluster (caller resolves via :mod:`cluster_fold`); we always include
    ``session_id`` itself so the single-session case behaves identically.

    Empty worker responses MUST NOT clobber cached values — the user's
    switch_model selection is the source of truth in that race.
    """
    sids: list[str] = list(cluster_members or [])
    if session_id not in sids:
        sids.append(session_id)
    get_info = getattr(service, "get_creature_info", None)
    if not callable(get_info):
        return
    for sid in sids:
        meta = meta_registry.get(sid)
        if meta is None or not meta.get("on_node"):
            continue
        cid = meta.get("creature_id") or sid
        try:
            info = await get_info(cid)
        except Exception:  # pragma: no cover - defensive
            info = None
        if info is None:
            continue
        meta["creature_name"] = str(getattr(info, "name", "") or own_name(meta))
        new_model = str(getattr(info, "model", "") or "")
        new_llm_name = str(getattr(info, "llm_name", "") or "")
        if new_model:
            meta["model"] = new_model
        if new_llm_name:
            meta["llm_name"] = new_llm_name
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


async def _drop_ended(
    meta_registry: dict[str, dict[str, Any]],
    service: "TerrariumService",
    by_cid: dict[str, Any],
) -> None:
    """Forget the sessions whose worker says that it runs them no more.

    A session with a creature in ``by_cid``, or on a worker that did not answer,
    stays.
    """
    connected = set(getattr(service, "connected_nodes", tuple)())
    connected -= set(getattr(service, "_unanswered", ()))
    for session_id, meta in list(meta_registry.items()):
        node = meta.get("on_node")
        ids = {meta.get("creature_id"), *(meta.get("creature_ids") or ())}
        if node not in connected or ids & by_cid.keys():
            continue
        try:
            graph = await service.service_for(node).get_graph(session_id)
        except Exception:
            continue
        if graph is None and meta_registry.get(session_id) is meta:
            meta_registry.pop(session_id)


async def refresh_all_remote_creature_meta(
    meta_registry: dict[str, dict[str, Any]],
    service: "TerrariumService",
) -> None:
    """Refresh every remote metadata entry from one creature-list fan-out.

    Worker-side switch_model paths that do not call the host's
    ``/creatures/{cid}/model`` route (the ``/model`` slash command,
    ``PluginContext.switch_model``, and the compact-LLM swap) update
    only the worker's ``Agent.llm`` and never notify the host's
    ``_meta`` cache. Sync read paths — ``lifecycle.list_sessions``,
    ``lifecycle.list_creatures``, and the legacy ``GET /agents``
    aliases — return the stale cached identifier.

    One service call synchronizes all cached entries before synchronous readers
    use them. Empty worker values never replace a previously confirmed selection.
    """
    list_creatures_fn = getattr(service, "list_creatures", None)
    if not callable(list_creatures_fn):
        return
    try:
        infos = await list_creatures_fn()
    except Exception:  # pragma: no cover - defensive
        return
    by_cid: dict[str, Any] = {}
    for info in infos or ():
        cid = getattr(info, "creature_id", "") or ""
        if cid:
            by_cid[cid] = info
    await _drop_ended(meta_registry, service, by_cid)
    for meta in meta_registry.values():
        if not meta.get("on_node"):
            continue
        cid = meta.get("creature_id") or ""
        info = by_cid.get(cid)
        if info is None:
            continue
        meta["creature_name"] = str(getattr(info, "name", "") or own_name(meta))
        new_model = str(getattr(info, "model", "") or "")
        new_llm_name = str(getattr(info, "llm_name", "") or "")
        if new_model:
            meta["model"] = new_model
        if new_llm_name:
            meta["llm_name"] = new_llm_name
        meta["running"] = bool(getattr(info, "is_running", meta.get("running", True)))
        meta["is_privileged"] = bool(
            getattr(info, "is_privileged", meta.get("is_privileged", False))
        )
        copy_capabilities_meta(meta, info)
        copy_usage_meta(meta, info)
