"""Which pearls, and which versions of them, each tool call made."""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.session.pearls.fold import event_version_id, fold_pearls
from kohakuterrarium.session.pearls.read import (
    ever_by_others,
    pearl_events,
    session_agents,
)
from kohakuterrarium.session.store.events.digest import job_of


@dataclass(frozen=True)
class PearlRef:
    """A version of a pearl: ``number`` as the page shows it, and its title then."""

    pearl_id: str
    number: int
    kind: str
    title: str


def pearls_by_call(
    store: Any, agent: str, branch_view: dict | None = None
) -> dict[str, tuple[PearlRef, ...]]:
    """The versions that calls made, by the id of the call (requires blocking).

    They are those that ``agent``'s branch has, and that it added to pearls of others.
    Of a pearl that a call changed twice the last one counts; one that the user deleted
    is left out.
    """
    agents = session_agents(store, agent) if ever_by_others(store) else [agent]
    found: dict[str, dict[str, PearlRef]] = {}
    for name in agents:
        view = branch_view if name == agent else None
        for job, ref in _made(pearl_events(store, name, view)):
            found.setdefault(job, {})[ref.pearl_id] = ref
    return {job: tuple(refs.values()) for job, refs in found.items()}


def _made(events: list[dict[str, Any]]) -> Iterator[tuple[str, PearlRef]]:
    refs = {
        one: PearlRef(
            pearl["pearl_id"], version["number"], pearl["kind"], version["title"]
        )
        for pearl in fold_pearls(events)
        for version in pearl["versions"]
        for one in version["ids"]
    }
    for event in events:
        shown = event.get("canvas_preview")
        named = shown if isinstance(shown, dict) else event
        ref = refs.get(str(named.get("version_id") or event_version_id(event)))
        if ref is not None and (job := job_of(event)):
            yield job, ref


__all__ = ["PearlRef", "pearls_by_call"]
