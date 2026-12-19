"""Cross-check every windowed resume in the suite against the whole-log resume."""

import os

from kohakuterrarium.core.conversation.continuation import load_persisted_branch_view
from kohakuterrarium.session.history.replay import (
    index_parent_paths,
    resolve_selected_branches,
)
from kohakuterrarium.session.resume import window as window_module
from kohakuterrarium.session.resume.branch import prepare_saved_snapshot

_real = window_module.read_resume_window
FAILURES: list[str] = []


def _log(line: str) -> None:
    path = os.environ.get("KT_RESUME_SHADOW_LOG")
    if path:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")


def shadowed_read_resume_window(store, namespace, *, replay, needs_replay):
    """Run the windowed read, then fail the test if the whole log disagrees."""
    window = _real(store, namespace, replay=replay, needs_replay=needs_replay)
    try:
        # Read below ``get_events`` so scan-budget tests do not count this pass.
        events = list(store._iter_events(namespace))
        digest_of = getattr(store, "event_digest", None)
        if callable(digest_of):
            digest = digest_of(namespace)
            view = load_persisted_branch_view(store, namespace)
            if digest.regular:
                expected = resolve_selected_branches(
                    events, index_parent_paths(events), view
                )
                if digest.select(view) != expected:
                    FAILURES.append(f"{namespace}: digest selection differs")
        if window is None:
            _log(f"full {namespace} events={len(events)}")
            return window
        _log(f"window {namespace} events={len(events)} skipped={window.skipped}")
        full = prepare_saved_snapshot(store, namespace, events)
        if full != window.prepared:
            _log(f"DIFF full={full!r}")
            _log(f"DIFF window={window.prepared!r}")
            FAILURES.append(f"{namespace}: windowed checkpoint differs from whole log")
    except Exception as exc:  # noqa: BLE001 - reported through FAILURES
        FAILURES.append(f"{namespace}: shadow check raised {exc!r}")
    return window
