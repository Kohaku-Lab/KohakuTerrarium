"""The saved history of a team on several machines, read as that of one session."""

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session import run_state
from kohakuterrarium.session.history.records import history_detail
from kohakuterrarium.session.machines.holder import HOST_NODE
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.session_index.folding import called
from kohakuterrarium.studio.persistence.store import session_targets
from kohakuterrarium.studio.persistence.teams.teams import Part, in_removed, key_of
from kohakuterrarium.terrarium.multi_node.channels.reading import join_histories
from kohakuterrarium.terrarium.service.dto import recorded_channel_message
from kohakuterrarium.terrarium.service.history import channel_list_page

Index = dict[str, Any]

CHANNEL = "ch:"


def join_indexes(
    parts: list[tuple[Part, Index | None]], is_here: Callable[[str], bool]
) -> Index:
    """The history index of a team, with ``parts`` that say what is missing of it.

    An index is None where the part is gone or cannot be read. ``is_here`` says
    whether a machine is connected.
    """
    read = [(part, index) for part, index in parts if index is not None]
    lead = read[0][1]
    said = called(
        {**index, "node_id": part.node, "created_at": index["meta"].get("created_at")}
        for part, index in read
    )
    metas = [index["meta"] for _part, index in read]
    channels = {
        one.get("name"): one
        for meta in reversed(metas)
        for one in meta.get("terrarium_channels") or ()
    }
    return {
        **lead,
        "meta": {
            **lead["meta"],
            "name": next((meta["name"] for meta in metas if meta.get("name")), ""),
            "agents": _once(meta.get("agents") for meta in metas),
            "terrarium_channels": list(channels.values()),
            "last_active": max(str(meta.get("last_active") or "") for meta in metas),
        },
        **{key: said[key] for key in ("title", "summary", "preview")},
        "targets": _targets(read),
        "names": {
            own: name
            for _part, index in reversed(read)
            for own, name in (index.get("names") or {}).items()
        },
        "viewer_agents": _once(index.get("viewer_agents") for _part, index in read),
        "parts": [_describe(part, index, is_here) for part, index in parts],
    }


def with_removed(index: Index, removed: Iterable[Part]) -> Index:
    """The index of a session with the creatures that were removed from it on other
    machines, behind its own."""
    targets, names = list(index["targets"]), {}
    for part in removed:
        names |= {key_of(one, part): name for one, name in part.creatures.items()}
    at = sum(not one.startswith(CHANNEL) for one in targets)
    return {
        **index,
        "targets": [*targets[:at], *names, *targets[at:]],
        "names": {**(index.get("names") or {}), **names},
    }


def places_of(target: str, parts: list[Part]) -> list[tuple[Part, str]]:
    """The parts that may have ``target``, each with the name it has there. Who was removed
    is found by its key, and by its name when nobody else has that."""
    if (found := in_removed(target, parts)) is not None:
        return [found]
    name, at, node = target.rpartition("@")
    there = [part for part in parts if not part.removed]
    named = [(part, name) for part in there if at and part.node == node]
    left = [one for one in parts if one.removed and target in one.creatures]
    return [
        *((part, target) for part in there),
        *named,
        *((p, target) for p in left[::-1]),
    ]


def team_channel(
    paths: Iterable[Path], target: str, session_id: str
) -> list[dict[str, Any]]:
    """All messages of a channel that the machines of a team recorded (blocking)."""
    name = target.removeprefix(CHANNEL)
    known, histories = False, []
    for path in paths:
        store = SessionStore.open_readonly(path)
        try:
            known = known or target in session_targets(store, store.load_meta())
            rows = store.with_decisions(store.get_channel_messages(name))
        finally:
            store.close(update_status=False)
        histories.append([recorded_channel_message(name, row) for row in rows])
    if not known and not any(histories):
        raise NotFoundError(f"Target not found in session {session_id}: {target}")
    return join_histories(histories)


def team_channel_page(
    paths: list[Path], target: str, session_name: str, **page: Any
) -> dict[str, Any]:
    """One page of a channel of a team (blocking)."""
    messages = team_channel(paths, target, session_name)
    name = target.removeprefix(CHANNEL)
    page = {key: value for key, value in page.items() if key in _PAGE_KEYS}
    return {
        **channel_list_page(messages, session_name, name, **page),
        "target": target,
        "session_name": session_name,
    }


def team_channel_detail(
    paths: list[Path], target: str, session_name: str, **record: Any
) -> dict[str, Any]:
    """The full value behind a preview on such a page (blocking)."""
    messages = team_channel(paths, target, session_name)
    return history_detail(
        None, target, session_id=session_name, channel_messages=messages, **record
    )


_PAGE_KEYS = ("limit", "before", "after", "history_id", "around")


def _targets(read: list[tuple[Part, Index]]) -> list[str]:
    """Creatures, then channels; a creature of a name that is taken says its machine."""
    creatures: list[str] = []
    channels: list[str] = []
    for part, index in read:
        for target in index["targets"]:
            if target.startswith(CHANNEL):
                channels.append(target)
            else:
                taken = target in creatures
                creatures.append(f"{target}@{part.node}" if taken else target)
    return _once([creatures, channels])


def _describe(
    part: Part, index: Index | None, is_here: Callable[[str], bool]
) -> dict[str, Any]:
    """A part for the page; ``state`` is ``gone``, ``away`` or empty when it is whole.

    One is ``away`` when its machine, that is not connected, may know more than
    what is saved here.
    """
    meta = (index or {}).get("meta") or {}
    state = "gone" if index is None else ""
    if index is not None and part.node != HOST_NODE and not is_here(part.node):
        row = {**meta, "lifecycle": run_state.read_lifecycle(meta)}
        reason = run_state.saved_stop_reason({**row, "node_id": part.node})
        state = "away" if reason == run_state.STOP_AWAY else ""
    return {
        "name": part.name,
        "node_id": part.node,
        "agents": list(meta.get("agents") or ()),
        "state": state,
    }


def _once(lists: Iterable[Iterable[str] | None]) -> list[str]:
    return list(dict.fromkeys(one for names in lists for one in names or ()))


__all__ = [
    "CHANNEL",
    "join_indexes",
    "places_of",
    "team_channel_detail",
    "team_channel_page",
    "with_removed",
]
