"""Read one creature's pearls, their versions and their content from its session."""

import re
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.llm.media.stored import (
    is_returnable,
    resolve_artifact_file,
    was_deleted,
)
from kohakuterrarium.session.conversation.chosen import load_persisted_branch_view
from kohakuterrarium.session.history.branch_paths import _coerce_branch_view
from kohakuterrarium.session.machines.holder import HIDDEN_PEARLS
from kohakuterrarium.session.pearls.fold import fold_pearls, gone_pearls, read_pearls
from kohakuterrarium.session.pearls.record import (
    PICTURES,
    is_by_others,
    is_deletion,
    own_file,
)

_LISTED = (
    "version_id",
    "ids",
    "number",
    "title",
    "media_type",
    "size",
    "made_by",
    "by",
    "made_at",
    "change",
    "recorded",
    "artifact",
)


def _events(store: Any, agent: str, branch_view: dict | None, *, every: bool) -> list:
    """The events pearls are read from: on one branch, or on ``every`` branch.

    A deletion that the session has yet to record counts as its last event.
    """
    events = _recorded(store, agent, branch_view, every=every)
    return events + _not_in(events, store, agent)


def pearl_events(
    store: Any, agent: str, branch_view: dict | None = None
) -> list[dict[str, Any]]:
    """The events that one conversation branch has of ``agent``'s pearls, oldest first."""
    return _events(store, agent, branch_view, every=False)


def events_of(store: Any, agent: str) -> list[dict[str, Any]]:
    """The events of ``agent``'s pearls on every branch, oldest first."""
    return _events(store, agent, None, every=True)


def can_return(store: Any, pearl: dict[str, Any]) -> bool:
    """Whether the content of every version of a deleted ``pearl`` is kept."""
    names = {version["artifact"] for version in pearl["versions"]}
    return all(is_returnable(store.artifacts_dir, name) for name in names)


def hidden_pearls(store: Any) -> list[dict[str, Any]]:
    """The deletions this file knows and does not record, each with its ``creature``."""
    rows = store.meta.get(HIDDEN_PEARLS) or []
    return [
        row
        for name in dict.fromkeys(row["creature"] for row in rows)
        for row in _not_in(_recorded(store, name, None, every=True), store, name)
    ]


def recorded_version(store: Any, agent: str, version_id: str) -> dict[str, Any] | None:
    """The event that recorded ``version_id``, on any branch."""
    rows = _recorded(store, agent, None, every=True)
    return next((row for row in rows if row.get("version_id") == version_id), None)


def version_records(store: Any, agent: str) -> dict[str, list[dict[str, Any]]]:
    """What the shown branch records of each of ``agent``'s pearls, oldest first.

    Each record with the ``number`` its version has; a rename has that of the version
    before it.
    """
    events = _events(store, agent, None, every=False)
    found: dict[str, list[dict[str, Any]]] = {}
    for pearl in fold_pearls(events):
        numbers = {
            one: version["number"]
            for version in pearl["versions"]
            for one in version["ids"]
        }
        found[pearl["pearl_id"]] = [
            {**event, "number": numbers[event["version_id"]]}
            for event in events
            if event.get("pearl_id") == pearl["pearl_id"]
            and event.get("version_id") in numbers
        ]
    return found


def deletions(store: Any, agent: str) -> list[dict[str, Any]]:
    """The last record of every pearl that is deleted on any branch, oldest first."""
    events = _recorded(store, agent, None, every=True)
    gone = read_pearls(events)[1]
    found: dict[str, dict[str, Any]] = {}
    for event in events:
        if is_deletion(event) and event["pearl_id"] in gone:
            found.pop(event["pearl_id"], None)
            found[event["pearl_id"]] = event
    return list(found.values())


def ever_by_others(store: Any) -> bool:
    """Whether the file records a change of a pearl by another than its maker.

    Requires blocking.

    Every event is read for it once, in a file that does not say so itself.
    """
    noted = store.pearls_by_others()
    if noted is None:
        noted = any(
            is_by_others(event)
            for name in store.written_namespaces() or ()
            for event in _recorded(store, name, None, every=True)
        )
        store.note_pearls_by_others(noted)
    return noted


def hidden_files(store: Any) -> set[str]:
    """The artifacts that went with a deletion this file knows and does not record."""
    if not store.meta.get(HIDDEN_PEARLS):
        return set()
    named = {name for row in hidden_pearls(store) for name in row["artifacts"]}
    return {name for name in named if was_deleted(store.artifacts_dir, name)}


def _not_in(events: list, store: Any, agent: str) -> list[dict[str, Any]]:
    rows = [
        row for row in store.meta.get(HIDDEN_PEARLS) or [] if row["creature"] == agent
    ]
    if not rows:
        return []
    recorded = {event.get("version_id") for event in events}
    return [row for row in rows if row["version_id"] not in recorded]


def _recorded(
    store: Any, agent: str, branch_view: dict | None, *, every: bool
) -> list[dict[str, Any]]:
    """What the session records of pearls.

    Without ``branch_view`` the branch counts that the session shows. An app keeps one
    state for all branches, so state events always count.
    """
    shown = branch_view or load_persisted_branch_view(store, agent)
    view = _coerce_branch_view(shown)
    digest = store.event_digest(agent)
    with store.digest_lock:
        seqs = digest.pearl_seqs() if digest.complete else None
        selected = {} if every else digest.select(view)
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


def last_place(store: Any, agent: str) -> dict[str, Any]:
    """Where a change by the user belongs while ``agent`` does not run.

    That is the last turn of the branch the session shows, as fields for
    ``append_event``; empty before the first turn.
    """
    view = _coerce_branch_view(load_persisted_branch_view(store, agent))
    digest = store.event_digest(agent)
    with store.digest_lock:
        selected = digest.select(view)
    if not selected:
        return {}
    *before, last = sorted(selected)
    return {
        "turn_index": last,
        "branch_id": selected[last],
        "parent_branch_path": [(turn, selected[turn]) for turn in before],
    }


def list_pearls(
    store: Any, agent: str, branch_view: dict | None = None
) -> list[dict[str, Any]]:
    """The pearls one conversation branch shows, without page data or content.

    What a bud has from its original, and has not changed, is listed there.
    """
    return listed_pearls(store, agent, branch_view)[0]


def listed_pearls(
    store: Any, agent: str, branch_view: dict | None = None
) -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    """:func:`list_pearls`, and the pearls the user deleted: the artifacts of each."""
    pearls, deleted = read_pearls(_events(store, agent, branch_view, every=False))
    return [listed_pearl(pearl) for pearl in pearls if not pearl["inherited"]], deleted


def listed_pearl(pearl: dict[str, Any]) -> dict[str, Any]:
    """A pearl as a list shows it, without page data or content."""
    return {
        "pearl_id": pearl["pearl_id"],
        "kind": pearl["kind"],
        "title": pearl["title"],
        "surface": pearl["surface"],
        "in_chat": in_chat(pearl),
        "versions": [
            {key: version.get(key) for key in _LISTED} for version in pearl["versions"]
        ],
    }


def shown_pearls(store: Any, agent: str) -> list[dict[str, Any]]:
    """The pearls of the branch ``agent`` shows, with the data and state of pages."""
    return fold_pearls(_events(store, agent, None, every=False))


def in_chat(pearl: dict[str, Any]) -> bool:
    """Whether a message of the chat shows the picture of ``pearl`` too."""
    return any(not own_file(version["artifact"]) for version in pearl["versions"])


def every_pearl(store: Any, agent: str) -> list[dict[str, Any]]:
    """``agent``'s pearls with their versions on every branch."""
    return fold_pearls(_events(store, agent, None, every=True))


def is_deleted(store: Any, agent: str, pearl_id: str) -> bool:
    """Whether the user deleted this pearl of any creature of the session."""
    return any(
        pearl_id in read_pearls(_events(store, name, None, every=True))[1]
        for name in session_agents(store, agent)
    )


def session_agents(store: Any, first: str) -> list[str]:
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
    for name in session_agents(store, agent):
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
        for name in session_agents(store, agent)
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


def one_pearl(store: Any, agent: str, pearl_id: str) -> tuple[str, dict[str, Any]]:
    """``(creature, pearl)`` on the branch it shows, as :func:`shown_pearls` gives it.

    ``agent``'s own comes before one of another creature with this id.
    """
    for name in session_agents(store, agent):
        for pearl in shown_pearls(store, name):
            if pearl["pearl_id"] == pearl_id:
                return name, pearl
    raise NotFoundError("This pearl is not in the session.")


def find_version(
    store: Any, agent: str, pearl_id: str, version_id: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    """``(pearl, version)`` for one version on any branch."""
    for pearl in every_pearl(store, agent):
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


def pearl_lists(
    store: Any, agent: str, branch_view: dict | None = None
) -> dict[str, Any]:
    """The answer for a client: ``pearls`` and ``deleted`` of :func:`listed_pearls`.

    ``returnable`` has the newest version id of each deleted one that can come back.
    """
    pearls, deleted = listed_pearls(store, agent, branch_view)
    gone = gone_pearls(events_of(store, agent)) if deleted else {}
    returnable = {
        pearl_id: pearl["versions"][-1]["version_id"]
        for pearl_id, pearl in gone.items()
        if pearl_id in deleted and can_return(store, pearl)
    }
    return {
        "recorded": True,
        "pearls": pearls,
        "deleted": deleted,
        "returnable": returnable,
    }


def read_version(
    store: Any, agent: str, pearl_id: str, version_id: str
) -> dict[str, Any]:
    """The answer for a client that opens one version, see :func:`version_detail`."""
    pearl, version = find_version(store, agent, pearl_id, version_id)
    return version_detail(pearl, version, version_content(store, version))


def read_content(
    store: Any, agent: str, pearl_id: str, version_id: str
) -> dict[str, Any]:
    """The bytes and media type of one version's content file."""
    _, version = find_version(store, agent, pearl_id, version_id)
    return {
        "content": version_content(store, version),
        "media_type": version["media_type"],
    }


def version_detail(
    pearl: dict[str, Any], version: dict[str, Any], content: bytes
) -> dict[str, Any]:
    """One version: its text, a page's data and saved state, or image facts."""
    detail = {
        "pearl_id": pearl["pearl_id"],
        "version_id": version["version_id"],
        "kind": pearl["kind"],
        "title": version["title"],
        "media_type": version["media_type"],
    }
    if pearl["kind"] == "page":
        detail["html"] = content.decode("utf-8")
        detail["data"] = version.get("data")
        detail["allowed_hosts"] = version.get("allowed_hosts") or []
        detail["state"] = pearl["state"]
    elif pearl["kind"] not in PICTURES:
        detail["text"] = content.decode("utf-8")
    return detail
