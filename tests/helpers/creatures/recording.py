"""A session output that writes the log of ``alice`` into a real session file."""

from types import SimpleNamespace
from typing import Any

from kohakuterrarium.session.output.output import SessionOutput
from kohakuterrarium.session.store import SessionStore


def agent_at(turn: Any = 2, branch: Any = 1, path: Any = (), **parts: Any) -> Any:
    """What a session output reads of an agent: its place, and the given parts."""
    path = list(path) if isinstance(path, tuple) else path
    place = {"_turn_index": turn, "_branch_id": branch, "_parent_branch_path": path}
    return SimpleNamespace(**place, **parts)


class Recording:
    """One process that has the session file open and records ``agent`` into it."""

    def __init__(self, path: Any, agent: Any = None, **options: Any) -> None:
        self.agent = agent
        self.namespace = options.get("event_key_prefix") or "alice"
        self.store = SessionStore(path)
        self.out = SessionOutput("alice", self.store, agent, **options)

    def tell(self, activity: str, detail: str = "", **metadata: Any) -> None:
        """Report an activity as the router does."""
        self.out.on_activity_with_metadata(activity, detail, metadata)

    async def rows(self, *kinds: str) -> list[dict]:
        """The rows of these types, or all, once everything reported is written."""
        await self.out.drain()
        events = self.store.get_events(self.namespace)
        return [event for event in events if not kinds or event["type"] in kinds]

    async def totals(self) -> dict:
        """The token counts a resumed creature goes on from."""
        await self.out.drain()
        return self.store.state.get(f"{self.namespace}:token_usage")

    def end(self) -> None:
        """End the process: the file is closed and nobody told the output."""
        self.store.close(update_status=False)
