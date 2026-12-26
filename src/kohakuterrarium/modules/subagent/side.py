"""Side conversations of the user with a copy of the creature's context (``/btw``).

The creature is not told of them, and they go on while it works.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.conversation.context_snapshot import capture_context
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.errors import ConflictError
from kohakuterrarium.llm.cost import add_cost
from kohakuterrarium.modules.subagent.record import as_read, as_said

if TYPE_CHECKING:
    from kohakuterrarium.modules.subagent.manager import SubAgentJob

# The name under which the use of the creature lists what they take.
ROLE = "btw"
_TOKENS = ("total_tokens", "prompt_tokens", "completion_tokens", "cached_tokens")
_FORK = "fork"


def side_title(task: str) -> str:
    """Immediate bounded label while the session summary service refines it."""
    text = " ".join(task.split()).strip("\"'`")
    if len(text) > 80:
        text = (text[:79].rsplit(" ", 1)[0] or text[:79]).rstrip(" ,;:") + "…"
    return text or "By the way"


@dataclass(frozen=True)
class Side:
    """The side conversation that a run belongs to.

    ``run`` is its number in the session and ``inherited`` how many messages of it
    are the creature's, both None for a new one; ``spent`` is what the runs before
    this one took. One that ``goes_on`` takes up the question that is still open.
    """

    title: str
    turn: int = 1
    run: int | None = None
    inherited: int | None = None
    spent: dict[str, Any] = field(default_factory=dict)
    goes_on: bool = False

    def total(self, facts: dict[str, Any]) -> dict[str, Any]:
        """``facts`` of this run with what the whole conversation took."""
        whole = dict(facts)
        add_cost(whole, self.spent)
        for name in _TOKENS:
            whole[name] = facts.get(name, 0) + self.spent.get(name, 0)
        return whole


def _next_side(meta: dict[str, Any], task: str, goes_on: bool) -> Side:
    """The run after the one that ``meta`` describes."""
    return Side(
        title=meta.get("title") or side_title(task),
        turn=meta.get("side_turn", 1) + 1,
        run=meta["run"],
        inherited=meta.get("inherited_message_count", 0),
        spent=meta,
        goes_on=goes_on,
    )


class SideConversationMixin:
    """Start, reopen, and continue the user's private side conversations."""

    # Owned by the manager.
    _on_tool_activity: Callable[..., None] | None

    def _init_sides(self) -> None:
        # Those whose next run is being started.
        self._continuing: set[str] = set()

    def check_sides(self) -> None:
        """Raise where the user cannot ask anything beside the conversation."""
        host = self._host_agent
        if host is not None and not host.config.fork_enabled:
            raise ValueError(
                "Context forks and /btw are disabled (fork_enabled: false)"
            )
        if self.get_config(_FORK) is None:
            raise ValueError("The fork sub-agent is unavailable")

    def sides(self) -> list[dict[str, Any]]:
        """What is known of every side conversation of this creature, the newest first."""
        store, known = self._session_store, {}
        rows = (
            store.list_subagent_runs(parent=self._parent_name, name=_FORK)
            if store
            else []
        )
        for row in rows:
            if (row["meta"] or {}).get("audience") == "user":
                known[row["job_id"]] = as_read(row["meta"])
        for job_id, job in self._jobs.items():
            if job.for_user:
                known[job_id] = job.record.meta(job.result)
        newest = reversed(known.values())
        return sorted(newest, key=lambda m: m.get("started_at") or 0, reverse=True)

    def newest_side(self, way: str = "") -> str:
        """The newest one, or of those with this ``way_on``; empty when there is none."""
        fits = (m["job_id"] for m in self.sides() if way in ("", m["way_on"]))
        return next(fits, "")

    def side_conversation(self, job_id: str) -> tuple[Conversation, dict[str, Any]]:
        """The conversation of a side run of this creature and what is known of it."""
        job = self._jobs.get(job_id)
        if job is not None:
            if job.subagent is None or job.subagent.side is None:
                raise ValueError("Not a /btw conversation")
            return job.subagent.conversation, job.record.meta(job.result)
        store = self._session_store
        row = (
            store.find_subagent_run(job_id, parent=self._parent_name) if store else None
        )
        if row is None or (row.get("meta") or {}).get("audience") != "user":
            raise ValueError("Side conversation not found for this creature")
        meta, said = store.load_subagent_run(row["parent"], row["name"], row["run"])
        if not said:
            raise ValueError("Side conversation has no saved context")
        return as_said(said, meta, runs=False), {
            **as_read(meta),
            "name": row["name"],
            "run": row["run"],
        }

    async def start_side(self, task: str) -> str:
        self.check_sides()
        job_id = await self.spawn(_FORK, task, side=Side(side_title(task)))
        await self._kept(job_id)
        self._tell_started(job_id)
        return job_id

    async def side_goes_on(self, job_id: str) -> bool:
        """Go on beyond the money limit that ended a side conversation, which raises it
        where nobody did yet; False when none ended it."""
        _, meta = self.side_conversation(job_id)
        if meta["way_on"] != "more":
            return False
        await self._host_agent.allow_more()
        await self.continue_side(job_id)
        return True

    async def continue_side(self, job_id: str, task: str | None = None) -> str:
        """Ask a side conversation ``task``, or without one what is still open in it."""
        self.check_sides()
        if job_id in self._continuing or self.is_running(job_id):
            raise ConflictError(
                "Side conversation is still running; wait or stop it before following up"
            )
        self._continuing.add(job_id)
        try:
            conversation, meta = self.side_conversation(job_id)
            snapshot = capture_context(
                conversation, provenance=meta.get("source") or {}
            )
            goes_on = task is None
            task = meta.get("task", "") if goes_on else task
            await self.spawn(
                _FORK,
                task,
                job_id=job_id,
                snapshot=snapshot,
                side=_next_side(meta, task, goes_on),
            )
            await self._kept(job_id)
            self._tell_started(job_id, "" if goes_on else task)
            return job_id
        finally:
            self._continuing.discard(job_id)

    async def _kept(self, job_id: str) -> None:
        """Wait until the session has the question of a run that was just started."""
        if (job := self._jobs.get(job_id)) is not None:
            await job.record.begun(job.task)

    def _tell_started(self, job_id: str, question: str = "") -> None:
        """``question`` is what a follow-up asks; the title says the first one."""
        self._notify_side("btw_started", question, self.side_conversation(job_id)[1])

    def _tell_side_spent(
        self,
        job: "SubAgentJob",
        kind: str,
        tool: str,
        detail: str,
        extra: dict[str, Any] | None = None,
    ) -> None:
        """Count what a side conversation spent as spent by the creature.

        Every run of one is a job of its own there; what is said stays private.
        """
        if kind != "token_update" or self._on_tool_activity is None:
            return
        child = job.subagent
        count_as = f"{job.job_id}:{child.side.turn}"
        spent = {**child.runs_on(), "subagent": ROLE, **(extra or {})}
        self._on_tool_activity(ROLE, kind, tool, detail, count_as, spent)

    def _notify_side(self, kind: str, text: str, metadata: dict) -> None:
        router = getattr(self._host_agent, "output_router", None)
        if router is not None:
            router.notify_activity(kind, text, metadata=metadata)


__all__ = ["Side", "SideConversationMixin", "side_title"]
