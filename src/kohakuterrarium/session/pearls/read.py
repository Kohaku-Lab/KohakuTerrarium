"""Read one creature's pearls, their versions and their content from its session."""

from pathlib import Path
from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session.history.branch_paths import _coerce_branch_view
from kohakuterrarium.session.pearls.fold import fold_pearls
from kohakuterrarium.session.store.records.artifacts import resolve_artifact_file

_LISTED = (
    "version_id",
    "ids",
    "number",
    "title",
    "media_type",
    "size",
    "made_by",
    "made_at",
    "change",
    "recorded",
)


def _events(store: Any, agent: str, branch_view: dict | None, *, every: bool) -> list:
    """The events pearls are read from: on one branch, or on ``every`` branch.

    An app keeps one state for all branches, so state events always count.
    """
    digest = store.event_digest(agent)
    with store.digest_lock:
        seqs = digest.pearl_seqs() if digest.complete else None
        selected = {} if every else digest.select(_coerce_branch_view(branch_view))
    if seqs is None:
        events = store.get_events(agent)
    else:
        found = store.get_events_at_seqs(agent, seqs)
        events = [found[seq] for seq in seqs if seq in found]
    if every:
        return events
    return [
        event
        for event in events
        if event.get("type") == "widget_state"
        or not isinstance(event.get("turn_index"), int)
        or selected.get(event["turn_index"]) == event.get("branch_id")
    ]


def list_pearls(
    store: Any, agent: str, branch_view: dict | None = None
) -> list[dict[str, Any]]:
    """The pearls one conversation branch shows, without page data or content."""
    pearls = fold_pearls(_events(store, agent, branch_view, every=False))
    return [
        {
            "pearl_id": pearl["pearl_id"],
            "kind": pearl["kind"],
            "title": pearl["title"],
            "surface": pearl["surface"],
            "versions": [
                {key: version.get(key) for key in _LISTED}
                for version in pearl["versions"]
            ],
        }
        for pearl in pearls
    ]


def current_version(
    store: Any, agent: str, pearl_id: str, branch_view: dict | None = None
) -> dict[str, Any] | None:
    """The newest version of one pearl on a conversation branch."""
    for pearl in fold_pearls(_events(store, agent, branch_view, every=False)):
        if pearl["pearl_id"] == pearl_id:
            return pearl["versions"][-1]
    return None


def find_version(
    store: Any, agent: str, pearl_id: str, version_id: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    """``(pearl, version)`` for one version on any branch."""
    for pearl in fold_pearls(_events(store, agent, None, every=True)):
        if pearl["pearl_id"] != pearl_id:
            continue
        for version in pearl["versions"]:
            if version_id in version["ids"]:
                return pearl, version
    raise NotFoundError("This version is not in the session.")


def version_content(store: Any, version: dict[str, Any]) -> bytes:
    """The content file of ``version``."""
    return resolve_artifact_file(
        Path(store.artifacts_dir), version["artifact"]
    ).read_bytes()
