"""What agents of plugins did beside the creatures of the session, for the Debug page."""

import time
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.terminal.ktui.palette.entry import Entry


@dataclass(frozen=True)
class Run:
    """One record: ``id`` is what its events are kept under, ``host`` the creature."""

    id: str
    host: str
    plugin: str
    role: str
    began: float

    @property
    def label(self) -> str:
        return f"{self.plugin} · {self.role} · {self.when}"

    @property
    def when(self) -> str:
        return time.strftime("%m-%d %H:%M", time.localtime(self.began))

    def entry(self) -> Entry:
        return Entry(
            f"{self.plugin} · {self.role}",
            about=self.host,
            kind=self.when,
            action=self.id,
            words=self.id,
        )


async def runs_beside(agent: Any) -> list[Run]:
    """The records in the session of ``agent``, the newest first."""
    ask = getattr(agent, "session_tree", None)
    if ask is not None:
        nodes = (await ask()).get("nodes") or []
        found = [(node["id"], node) for node in nodes if node.get("plugin")]
    else:
        found = _recorded(agent.session_store)
    runs = [
        Run(name, one["host"], one["plugin"], one["role"], one.get("started_at") or 0)
        for name, one in found
    ]
    return sorted(runs, key=lambda run: run.began, reverse=True)


def _recorded(store: Any) -> list[tuple[str, dict[str, Any]]]:
    if store is None:
        return []
    found = []
    for one in store.discover_attached_agents():
        if "plugin" in one:
            name = one["namespace"]
            first = next((event for _, event in store.iter_events(name, 0)), {})
            found.append((name, {**one, "started_at": first.get("ts")}))
    return found


async def events_beside(agent: Any, run: Run, known: list[dict]) -> list[dict]:
    """All events of ``run``, of which those in ``known`` are here already."""
    ask = getattr(agent, "session_events", None)
    if ask is None:
        store = agent.session_store
        since = known[-1]["event_id"] if known else 0
        return [*known, *store.get_events(run.id, since_event_id=since)]
    events = list(known)
    while True:
        cursor = events[-1]["event_id"] if events else None
        page = await ask(run.id, cursor)
        events += page["events"]
        if page.get("next_cursor") is None:
            return events
