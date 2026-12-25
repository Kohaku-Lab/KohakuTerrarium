"""Attach agents to host-scoped session namespaces and detach them safely."""

import time
from typing import TYPE_CHECKING, Any
from weakref import WeakSet

from kohakuterrarium.session.errors import AlreadyAttachedError, NotAttachedError
from kohakuterrarium.session.output.beside import BesideOutput
from kohakuterrarium.session.output.output import SessionOutput
from kohakuterrarium.session.store.events.discovery import beside_role
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.core.agent import Agent
    from kohakuterrarium.session.session import Session
    from kohakuterrarium.session.store import SessionStore

logger = get_logger(__name__)

_ATTACHED_STATE_ATTR = "_wave_f_attach_state"
_attached_agents: WeakSet = WeakSet()


def _host_agent_name(session: "Session") -> str:
    """Return the host agent namespace for the given session."""
    agent = getattr(session, "agent", None)
    if agent is not None:
        cfg = getattr(agent, "config", None)
        name = getattr(cfg, "name", None) if cfg is not None else None
        if isinstance(name, str) and name:
            return name
    store = getattr(session, "store", None)
    if store is not None:
        try:
            meta = store.load_meta()
        except Exception as e:  # pragma: no cover - attachment uses fallback identity
            logger.warning("load_meta failed in attach", error=str(e), exc_info=True)
            meta = {}
        agents = meta.get("agents") if isinstance(meta, dict) else None
        if isinstance(agents, list) and agents:
            first = agents[0]
            if isinstance(first, str) and first:
                return first
    return "host"


def _attach_seq_state_key(host: str, role: str) -> str:
    return f"attach_seq:{host}:{role}"


def _next_attach_seq(store: "SessionStore", host: str, role: str) -> int:
    key = _attach_seq_state_key(host, role)
    try:
        existing = store.state.get(key)
    except (KeyError, TypeError):
        existing = None
    if isinstance(existing, int):
        next_seq = existing + 1
    else:
        next_seq = 0
    try:
        store.state[key] = next_seq
    except Exception as e:  # pragma: no cover - sequence persistence is best-effort
        logger.warning("Failed to persist attach_seq", error=str(e), exc_info=True)
    return next_seq


def _build_event_key_prefix(host: str, role: str, attach_seq: int) -> str:
    return f"{host}:attached:{role}:{attach_seq}"


def _emit_lineage(
    store: "SessionStore",
    host: str,
    *,
    event_type: str,
    agent_name: str,
    role: str,
    attach_seq: int,
    attached_by: str,
    session_id: str,
) -> None:
    payload = {
        "agent_name": agent_name,
        "role": role,
        "attached_by": attached_by,
        "session_id": session_id,
        "attach_seq": attach_seq,
        "ts": time.time(),
    }

    def report_result(future) -> None:
        try:
            future.result()
        except Exception as e:
            logger.warning(
                "Lineage event emit failed",
                event_type=event_type,
                error=str(e),
                exc_info=True,
            )

    try:
        store.submit(store.append_event, host, event_type, payload).add_done_callback(
            report_result
        )
    except Exception as e:
        logger.warning(
            "Lineage event emit failed",
            event_type=event_type,
            error=str(e),
            exc_info=True,
        )


def attach_agent_to_session(
    agent: "Agent",
    session: "Session",
    role: str,
    *,
    attached_by: str | None = None,
    opens: bool = True,
) -> None:
    """Attach an agent under a unique host-and-role namespace.

    Reattaching to the same session is idempotent; attachment to another session
    requires explicit detachment first. With ``opens`` viewers of the session open on
    it, as on the one that its user talks to.
    """
    store: "SessionStore | None" = getattr(session, "store", None)
    if store is None:
        raise ValueError("Session has no backing SessionStore")

    existing = getattr(agent, _ATTACHED_STATE_ATTR, None)
    if existing is not None:
        if existing.get("session") is session:
            return
        raise AlreadyAttachedError(
            "Agent already attached to a different session; "
            "call detach_from_session() first."
        )

    host = _host_agent_name(session)
    attach_seq = _next_attach_seq(store, host, role)
    prefix = _build_event_key_prefix(host, role, attach_seq)

    output = SessionOutput(
        agent.config.name,
        store,
        agent,
        capture_activity=True,
        event_key_prefix=prefix,
    )
    router = getattr(agent, "output_router", None)
    if router is not None and hasattr(router, "add_secondary"):
        router.add_secondary(output)

    state = {
        "session": session,
        "store": store,
        "host": host,
        "role": role,
        "attach_seq": attach_seq,
        "prefix": prefix,
        "output": output,
    }
    setattr(agent, _ATTACHED_STATE_ATTR, state)
    _attached_agents.add(agent)

    session_id = ""
    try:
        session_id = store.session_id
    except Exception as e:  # pragma: no cover - lineage tolerates missing session id
        logger.warning("session_id read failed", error=str(e), exc_info=True)

    _emit_lineage(
        store,
        host,
        event_type="agent_attached",
        agent_name=agent.config.name,
        role=role,
        attach_seq=attach_seq,
        attached_by=attached_by or agent.config.name,
        session_id=session_id,
    )

    # The host namespace contains lineage only, so viewers default to the latest
    # attached conversation without adding it to the main-agent registry.
    try:
        if opens:
            store.set_viewer_default_agent(prefix)
    except Exception as e:  # pragma: no cover - viewer metadata is best-effort
        logger.warning(
            "set_viewer_default_agent failed",
            namespace=prefix,
            error=str(e),
            exc_info=True,
        )

    logger.info(
        "Agent attached to session",
        agent_name=agent.config.name,
        host=host,
        role=role,
        attach_seq=attach_seq,
        session_id=session_id,
    )


def attach_beside(agent: "Agent", host: "Agent", plugin: str, role: str) -> None:
    """Record ``agent``, which ``plugin`` runs beside ``host``, in the session of ``host``.

    Each agent has a record of its own there, numbered on for the same ``role``. The log
    of ``host`` and what viewers open on stay as they are. Without a session nothing is
    recorded.
    """
    store = getattr(host, "session_store", None)
    if store is None:
        return
    name, whole_role = host.config.name, beside_role(plugin, role)
    number = _next_attach_seq(store, name, whole_role)
    namespace = _build_event_key_prefix(name, whole_role, number)
    about = {"plugin": plugin, "role": role, "attach_seq": number}
    output = BesideOutput(
        agent, store, namespace, about, lambda: _attached_agents.discard(agent)
    )
    agent.output_router.add_secondary(output)
    state = {
        "session": None,
        "store": store,
        "host": name,
        "role": whole_role,
        "attach_seq": number,
        "prefix": namespace,
        "output": output,
    }
    setattr(agent, _ATTACHED_STATE_ATTR, state)
    _attached_agents.add(agent)


def rebind_attached_agents(
    previous: "SessionStore",
    store: "SessionStore",
    old_host: str,
    host: str,
    event_ids: dict[str, Any],
) -> None:
    """Continue every agent attached under ``old_host`` in the copy of its session.

    The copy keeps their events under ``host``.
    """
    for agent in list(_attached_agents):
        state = getattr(agent, _ATTACHED_STATE_ATTR, None)
        if state is None or state["store"] is not previous or state["host"] != old_host:
            continue
        ids = event_ids.get(state["prefix"])
        prefix = _build_event_key_prefix(host, state["role"], state["attach_seq"])
        state["output"].rebind(
            store, ids.exact if ids is not None else None, prefix=prefix
        )
        state.update(store=store, host=host, prefix=prefix)


def attached_outputs(store: "SessionStore") -> list[SessionOutput]:
    """Output sinks of the agents attached to ``store``."""
    states = [getattr(a, _ATTACHED_STATE_ATTR, None) for a in list(_attached_agents)]
    return [s["output"] for s in states if s is not None and s["store"] is store]


def detach_agent_from_session(agent: "Agent") -> None:
    """Remove the attachment output, flush pending data, and record lineage."""
    state = getattr(agent, _ATTACHED_STATE_ATTR, None)
    if state is None:
        raise NotAttachedError("Agent is not attached to a session.")

    output: SessionOutput = state["output"]
    store: "SessionStore" = state["store"]
    host: str = state["host"]
    role: str = state["role"]
    attach_seq: int = state["attach_seq"]

    router = getattr(agent, "output_router", None)
    if router is not None and hasattr(router, "remove_secondary"):
        router.remove_secondary(output)
    output.stop_watching()

    try:
        if hasattr(store, "flush_or_hold"):
            store.flush_or_hold()
    except Exception as e:  # pragma: no cover - detachment must still complete
        logger.warning("Store flush on detach failed", error=str(e), exc_info=True)

    session_id = ""
    try:
        session_id = store.session_id
    except Exception as e:  # pragma: no cover - lineage tolerates missing session id
        logger.warning("session_id read failed", error=str(e), exc_info=True)

    _emit_lineage(
        store,
        host,
        event_type="agent_detached",
        agent_name=agent.config.name,
        role=role,
        attach_seq=attach_seq,
        attached_by=agent.config.name,
        session_id=session_id,
    )

    _attached_agents.discard(agent)
    try:
        delattr(agent, _ATTACHED_STATE_ATTR)
    except AttributeError:
        pass

    logger.info(
        "Agent detached from session",
        agent_name=agent.config.name,
        host=host,
        role=role,
        attach_seq=attach_seq,
        session_id=session_id,
    )


def get_attach_state(agent: "Agent") -> dict[str, Any] | None:
    """Return the agent's current attach-state dict, or ``None``."""
    state = getattr(agent, _ATTACHED_STATE_ATTR, None)
    if state is None:
        return None
    return dict(state)
