"""Read one creature's pearls, their versions and their content from its session."""

import re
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
    "artifact",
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


def _agents(store: Any, first: str) -> list[str]:
    """The creatures recorded in the session, ``first`` before the others."""
    return list(dict.fromkeys([first, *(store.load_meta().get("agents") or [])]))


def find_pearl(
    store: Any,
    agent: str,
    pearl_id: str,
    number: int | None = None,
    branch_view: dict | None = None,
) -> tuple[str, dict[str, Any], dict[str, Any], bytes] | None:
    """``(creature, pearl, version, content)`` of a pearl of the session.

    ``agent``'s own pearls are read on ``branch_view``, those of the others on the
    branch they show. Without ``number`` the version is the newest one.
    """
    for name in _agents(store, agent):
        view = branch_view if name == agent else None
        for pearl in fold_pearls(_events(store, name, view, every=False)):
            if pearl["pearl_id"] != pearl_id:
                continue
            for version in reversed(pearl["versions"]):
                if number in (None, version["number"]):
                    return name, pearl, version, version_content(store, version)
            return None
    return None


def session_pearls(
    store: Any, agent: str, branch_view: dict | None = None
) -> list[dict[str, Any]]:
    """Id, kind, title, newest number and creature of every pearl of the session."""
    return [
        {
            "pearl_id": pearl["pearl_id"],
            "kind": pearl["kind"],
            "title": pearl["title"],
            "latest": pearl["versions"][-1]["number"],
            "creature": name,
        }
        for name in _agents(store, agent)
        for pearl in list_pearls(store, name, branch_view if name == agent else None)
    ]


def pearl_with_content(
    store: Any,
    agent: str,
    digest: str,
    branch_view: dict | None = None,
    kind: str = "image",
) -> str:
    """The id of ``agent``'s ``kind`` pearl with a version of this content hash."""
    held = re.compile(rf"/{re.escape(digest)}[/.]")
    for pearl in reversed(list_pearls(store, agent, branch_view)):
        if pearl["kind"] == kind and any(
            held.search(version["artifact"] or "") for version in pearl["versions"]
        ):
            return pearl["pearl_id"]
    return ""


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
