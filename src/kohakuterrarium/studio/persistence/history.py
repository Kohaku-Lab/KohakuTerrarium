"""Read-only on-disk history (per-target) for saved sessions.

Builds history indexes and target payloads for saved or live sessions. Live
callers reuse the engine-owned store because reopening an actively written
SQLite file can fail on POSIX.
"""

from pathlib import Path
from typing import Any

from kohakuterrarium.errors import NotFoundError, SessionError, SessionNotFoundError
from kohakuterrarium.session.conversation.chosen import (
    encode_branch_view,
    load_persisted_branch_view,
)
from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.session.history.records import history_page
from kohakuterrarium.session.machines.holder import TEAM_WAS_KEY
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.member_names import member_names
from kohakuterrarium.studio.persistence.session_index.exchange import saved_summary
from kohakuterrarium.studio.persistence.session_index.first_said import first_said_in
from kohakuterrarium.studio.persistence.store import (
    session_history_payload,
    session_targets,
)
from kohakuterrarium.studio.persistence.session_index.folding import is_old_row
from kohakuterrarium.studio.persistence.viewer.agents import viewer_agent_names
from kohakuterrarium.terrarium.session.joined_name import title_in_meta


def history_index_from_store(store: SessionStore, session_name: str) -> dict[str, Any]:
    """Build session metadata and history targets from an open store."""
    try:
        meta = store.load_meta()
        targets = session_targets(store, meta)
        title, summary = title_in_meta(meta), saved_summary(meta)["text"]
        return {
            "session_name": session_name,
            # How the team was before tells nothing here, and it may be long.
            "meta": {key: one for key, one in meta.items() if key != TEAM_WAS_KEY},
            "converts": is_old_row(meta),
            "title": title,
            "summary": summary,
            "preview": "" if title or summary else first_said_in(store, meta),
            "targets": targets,
            "viewer_agents": viewer_agent_names(meta, store),
            "names": member_names(store, meta),
        }
    except Exception as e:
        raise SessionError(f"History index load failed: {e}") from e


def history_index_payload(path: Path) -> dict[str, Any]:
    """Return session metadata and history targets for a saved session.

    Missing paths are rejected before ``SessionStore`` can create them. Other
    load failures are wrapped in ``SessionError``.
    """
    path = Path(path)
    if not path.exists():
        raise SessionNotFoundError(f"Session not found: {path}")
    store: SessionStore | None = None
    try:
        store = SessionStore.open_to_read(path)
        return history_index_from_store(store, normalize_session_stem(path))
    except SessionError:
        raise
    except Exception as e:
        raise SessionError(f"History index load failed: {e}") from e
    finally:
        if store is not None:
            store.close(update_status=False)


def history_from_store(
    store: SessionStore,
    session_name: str,
    target: str,
    live_job_ids: set[str] | None = None,
) -> dict[str, Any]:
    """Build validated target history from an already-open store."""
    try:
        meta = store.load_meta()
        valid_targets = set(session_targets(store, meta))
        if target not in valid_targets:
            raise NotFoundError(f"Target not found in session: {target}")
        payload = session_history_payload(store, target, live_job_ids=live_job_ids)
        payload["session_name"] = session_name
        payload["meta"] = meta
        return payload
    except NotFoundError:
        raise
    except Exception as e:
        raise SessionError(f"History load failed: {e}") from e


def history_payload(
    path: Path,
    target: str,
    live_job_ids: set[str] | None = None,
) -> dict[str, Any]:
    """Return read-only history for an agent, root, or channel target.

    ``live_job_ids`` prevents active work from being synthesized as interrupted.
    Saved sessions omit it because unmatched starts are no longer running.
    Missing sessions and targets retain their typed errors; other failures are
    wrapped in ``SessionError``.
    """
    path = Path(path)
    if not path.exists():
        raise SessionNotFoundError(f"Session not found: {path}")
    store: SessionStore | None = None
    try:
        store = SessionStore.open_to_read(path)
        return history_from_store(
            store, normalize_session_stem(path), target, live_job_ids
        )
    except (NotFoundError, SessionError):
        raise
    except Exception as e:
        raise SessionError(f"History load failed: {e}") from e
    finally:
        # Deterministic closure prevents failed lookups from leaving Windows
        # file handles that block deletion.
        if store is not None:
            store.close(update_status=False)


def history_page_from_store(
    store: SessionStore,
    session_name: str,
    target: str,
    *,
    stream: str = "events",
    limit: int = 400,
    before: str | None = None,
    after: str | None = None,
    history_id: str | None = None,
    live_job_ids: set[str] | None = None,
    is_processing: bool = False,
    shared_paths: bool = False,
    around: str | None = None,
) -> dict[str, Any]:
    """Build a bounded paged history slice from an open session store.

    Channels are addressed by the ``ch:`` prefix on ``target`` and are always
    paged as the ``channel`` stream; agent/root targets page the ``events``
    (default) or ``snapshot`` stream. Reuses the shared session pager, so
    cursors, history identity, and byte bounds are identical to the live route.
    HTTP history routes reject unbounded full-log reads; CLI and Studio
    helpers may still call ``history_from_store`` / ``history_payload``.
    """
    meta = store.load_meta()
    known = target in set(session_targets(store, meta))
    if not known and target.startswith("ch:"):
        known = bool(store.get_channel_message_keys(target[3:]))
    if not known:
        raise NotFoundError(f"Target not found in session: {target}")
    return history_page(
        store,
        target,
        stream=stream,
        limit=limit,
        before=before,
        after=after,
        history_id=history_id,
        live_job_ids=tuple(sorted(live_job_ids or ())),
        is_processing=is_processing,
        envelope={
            "target": target,
            "session_name": session_name,
            "branch_view": encode_branch_view(
                load_persisted_branch_view(store, target)
            ),
        },
        shared_paths=shared_paths,
        **({"around": around} if around and target.startswith("ch:") else {}),
    )
