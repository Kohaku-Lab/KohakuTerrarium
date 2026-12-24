"""Structured diff between two saved sessions.

Compares replayed conversation messages, identifies their longest shared
prefix, and returns compact summaries of each divergent suffix.
"""

from pathlib import Path
from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.session.history.replay import replay_conversation
from kohakuterrarium.session.store import SessionStore


def _agents_for(
    meta: dict[str, Any], store: SessionStore, requested: str | None
) -> str:
    """Select one main or attached agent namespace for comparison.

    Without an explicit agent, ``viewer_default_agent`` takes precedence over
    the first main creature so attach-driven sessions use their active history.
    """
    main_agents = list(meta.get("agents") or [])
    attached_namespaces = [
        e["namespace"] for e in store.discover_attached_agents() if e.get("namespace")
    ]
    known_agents = main_agents + [
        n for n in attached_namespaces if n not in main_agents
    ]
    if requested is None:
        default = meta.get("viewer_default_agent")
        if isinstance(default, str) and default in known_agents:
            return default
        if not main_agents:
            raise NotFoundError("Session has no agents")
        return main_agents[0]
    if requested not in known_agents:
        raise NotFoundError(f"Agent not found in session: {requested}")
    return requested


def _flatten(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        chunks: list[str] = []
        for part in content:
            if isinstance(part, dict):
                if isinstance(part.get("text"), str):
                    chunks.append(part["text"])
                elif isinstance(part.get("content"), str):
                    chunks.append(part["content"])
            elif hasattr(part, "text"):
                t = getattr(part, "text") or ""
                if t:
                    chunks.append(t)
        return " ".join(chunks)
    return ""


def _msg_signature(msg: dict[str, Any]) -> tuple:
    """Return a stable, intentionally coarse message identity.

    Role, flattened text, and bounded tool-call signatures define equality;
    volatile fields such as timestamps and tool-call IDs do not.
    """
    role = msg.get("role", "")
    content = _flatten(msg.get("content", ""))
    tcs = msg.get("tool_calls") or []
    tc_sig = tuple(
        (
            (t or {}).get("function", {}).get("name", ""),
            ((t or {}).get("function", {}).get("arguments", "") or "")[:200],
        )
        for t in tcs
    )
    return (role, content, tc_sig)


def _summarize_msg(msg: dict[str, Any]) -> dict[str, Any]:
    """One-line summary of a message for the diff payload."""
    return {
        "role": msg.get("role", ""),
        "content_preview": _flatten(msg.get("content", ""))[:200],
        "has_tool_calls": bool(msg.get("tool_calls")),
        "name": msg.get("name", ""),
    }


def _replay_messages(
    store: SessionStore, fallback_name: str, agent_arg: str | None
) -> tuple[list[dict], str, str]:
    """Replay one side's messages from an open store."""
    meta = store.load_meta()
    name = str(meta.get("session_id") or fallback_name)
    agent = _agents_for(meta, store, agent_arg)
    events = store.get_events(agent)
    return (replay_conversation(events) if events else []), name, agent


def _load_messages(
    path: Path,
    agent_arg: str | None,
    store: SessionStore | None = None,
) -> tuple[list[dict], str, str]:
    """Replay one session and return ``(messages, name, agent)``.

    A supplied live store remains caller-owned. On-disk paths are checked
    before opening because ``SessionStore`` would otherwise create a missing
    file during a read-only diff.
    """
    if store is not None:
        return _replay_messages(store, normalize_session_stem(Path(path)), agent_arg)
    if not Path(path).exists():
        raise NotFoundError(f"Session not found: {path}")
    store = SessionStore.open_to_read(path)
    try:
        return _replay_messages(store, normalize_session_stem(path), agent_arg)
    finally:
        store.close(update_status=False)


def merge_diff_payload(
    a: tuple[list[dict], str, str],
    b: tuple[list[dict], str, str],
) -> dict[str, Any]:
    """Merge two loaded diff sides into the comparison payload.

    Both sides are ``(messages, session_name, agent)`` tuples as produced by
    :func:`_load_messages`. The merge is pure in-memory work, so callers that
    load each side on a store's affinity thread can run this on the event loop.
    """
    a_msgs, a_name, a_agent = a
    b_msgs, b_name, b_agent = b

    common = 0
    for ma, mb in zip(a_msgs, b_msgs):
        if _msg_signature(ma) == _msg_signature(mb):
            common += 1
            continue
        break

    a_diverge = a_msgs[common:]
    b_diverge = b_msgs[common:]

    return {
        "a": {"session_name": a_name, "agent": a_agent, "total_messages": len(a_msgs)},
        "b": {"session_name": b_name, "agent": b_agent, "total_messages": len(b_msgs)},
        "shared_prefix_length": common,
        "a_only": [_summarize_msg(m) for m in a_diverge],
        "b_only": [_summarize_msg(m) for m in b_diverge],
        "identical": not a_diverge and not b_diverge and len(a_msgs) == len(b_msgs),
    }


def build_diff_payload(
    a_path: Path,
    b_path: Path,
    *,
    agent: str | None,
    a_store: SessionStore | None = None,
    b_store: SessionStore | None = None,
) -> dict[str, Any]:
    """Compare one agent slice from two sessions.

    The payload contains the shared-prefix length and compact divergent
    suffixes; full message bodies remain server-side. Supplied live stores are
    reused because reopening actively written SQLite files can fail on POSIX.
    """
    a = _load_messages(a_path, agent, a_store)
    b = _load_messages(b_path, agent, b_store)
    return merge_diff_payload(a, b)
