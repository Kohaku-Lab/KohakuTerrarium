"""One wake of a Gem as a turn of its creature, and what came of it."""

import asyncio
from dataclasses import dataclass, field
from itertools import takewhile
from typing import Any

from kohakuterrarium.core.compact.shown import COMPACTION_ENDS
from kohakuterrarium.core.events import EventNotice, EventType, TriggerEvent
from kohakuterrarium.core.incoming.ways import ALONG
from kohakuterrarium.llm.cost import cost_fields
from kohakuterrarium.llm.message import TextPart, content_part_from_dict
from kohakuterrarium.session.store.events.discovery import is_beside
from kohakuterrarium.session.store.events.tally import CHILD_TOKEN_TYPES, event_turn
from kohakuterrarium.studio.gems.talk.reasons import why
from kohakuterrarium.studio.manage.afar.rows import live_exchanges
from kohakuterrarium.studio.manage.look import cut
from kohakuterrarium.studio.persistence.viewer.rollups import (
    creature_total_usage,
    Usage,
)
from kohakuterrarium.utils.refusal import Refusal

SAID_CHARS = 2000
# The whole answer of a wake that has nothing to tell, as its text asks for.
NOTHING = frozenset({"-", "–", "—"})
# Tools that change files; the tools of a Gem note themselves what they did.
CHANGING = frozenset({"write", "edit", "multi_edit", "notebook_edit"})
# Tools of which only their commands tell whether they change something.
COMMANDS = frozenset({"bash", "python"})
# Events that say what a turn, its sub-agents, helpers and pictures and a compaction used.
_USED = frozenset({"turn_token_usage"}) | CHILD_TOKEN_TYPES | COMPACTION_ENDS


@dataclass
class TurnReport:
    """How a wake went; ``outcome`` is done, failed or interrupted."""

    outcome: str = "done"
    error: str = ""
    said: str = ""
    calls: int = 0
    changed: bool = False
    # The commands it ran, which may have changed something.
    commands: list[str] = field(default_factory=list)
    tokens_in: int = 0
    tokens_cached: int = 0
    tokens_out: int = 0
    # The fields of ``llm.cost``; empty where nobody worked them out.
    cost: dict[str, float] = field(default_factory=dict)

    def take_tool(self, name: str, args: Any) -> None:
        """Note what a call of itself or of a sub-agent may have changed."""
        self.changed |= name in CHANGING
        if name in COMMANDS:
            given = args.values() if isinstance(args, dict) else [args]
            self.commands.append(" ".join(map(str, given)))

    def take_use(self, events: list[dict[str, Any]]) -> None:
        """What these events say was used, sub-agents and compactions included."""
        used = creature_total_usage(events, [])
        self.tokens_in = used["tokens_in"]
        self.tokens_cached = used["tokens_cached"]
        self.tokens_out = used["tokens_out"]
        self.cost = cost_fields(used)


async def run_turn(
    creature: Any,
    store: Any,
    text: str,
    reasons: list[str],
    pictures: list[dict[str, Any]],
    ways: list[dict[str, Any]],
    called: asyncio.Event,
    began: float,
) -> TurnReport:
    """Give ``text`` to the creature as an event of a timer and wait for its turn.

    The turns that its sub-agents and background commands bring back belong to it,
    until ``called`` is set because something else wants the creature. ``pictures``
    are parts of a message that belong to it, ``ways`` those of the letters in it.
    ``began`` is ``started`` of its entry in the diary, by which a page joins the two.
    """
    report, used = TurnReport(), []

    def count(key: str, event: dict[str, Any]) -> None:
        if is_beside(key):
            return
        match event.get("type"):
            case "tool_call":
                report.calls += 1
                report.take_tool(event.get("name", ""), event.get("args"))
            case "subagent_tool" if event.get("activity") == "tool_start":
                report.take_tool(event.get("tool_name", ""), event.get("detail"))
            case kind if kind in _USED:
                used.append(event)
            case "processing_error":
                words = (
                    event.get("error") or event.get("detail") or event.get("content")
                )
                if refusal := Refusal.of(event.get("refusal") or {}):
                    words = refusal.plain()
                report.error = cut(words or "the turn failed", 500)

    agent = creature.agent
    event = TriggerEvent(
        type=EventType.TIMER,
        content=(
            [TextPart(text), *filter(None, map(content_part_from_dict, pictures))]
            if pictures
            else text
        ),
        context={"trigger": "gem", ALONG: ways},
    )
    event.notice = EventNotice(
        "trigger_fired",
        f"[gem] {reasons[0]}",
        {
            "trigger_id": "gem",
            "event_type": event.type,
            "content": text,
            "why": [why(reason) for reason in reasons],
            "wake": began,
        },
    )
    store.subscribe(count)
    try:
        await agent.inject_event(event)
        if (creature.turn_status() or {}).get("state") not in ("failed", "interrupted"):
            await _until_settled(agent, called)
    finally:
        store.unsubscribe(count)
    # A job that still runs counts where its result arrives.
    running = agent.awaited_background
    report.take_use([one for one in used if one.get("job_id") not in running])
    state = (creature.turn_status() or {}).get("state")
    if state == "failed":
        report.outcome = "failed"
        report.error = report.error or "the turn failed"
    else:
        report.outcome = "interrupted" if state == "interrupted" else "done"
        report.error = ""
    last = live_exchanges(creature, 1)
    if last and report.outcome == "done":
        said = last[-1]["reply"].strip()
        report.said = "" if said in NOTHING else said[:SAID_CHARS]
    return report


async def _until_settled(agent: Any, called: asyncio.Event) -> None:
    """Wait for background work and its turns; once ``called``, for a turn only."""
    waits = [
        asyncio.create_task(agent.wait_until_settled()),
        asyncio.create_task(called.wait()),
    ]
    try:
        await asyncio.wait(waits, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for wait in waits:
            wait.cancel()
        await asyncio.gather(*waits, return_exceptions=True)
    await agent.wait_until_settled(enough=_yes)


async def _yes() -> bool:
    return True


def cost_of(
    store: Any, agent: str, turns: set[int], loose_since: float | None = None
) -> TurnReport:
    """What these turns of a creature cost, as its session has recorded them.

    Turns that no user began have no number: those since ``loose_since`` count.
    """

    def counts(event: dict[str, Any]) -> bool:
        turn = event_turn(event)
        return turn in turns if turn is not None else _is_since(event, loose_since)

    usage = Usage.of(store, agent)
    calls = sum(row[1] for turn, row in usage.tally.turns.items() if turn in turns)
    if loose_since is not None:
        newest = store.iter_events_reversed(agent)
        late = takewhile(lambda one: _is_since(one, loose_since), newest)
        calls += sum(
            one.get("type") == "tool_call" and event_turn(one) is None for one in late
        )
    report = TurnReport(calls=calls)
    report.take_use([e for e in usage.events if e.get("type") in _USED and counts(e)])
    return report


def _is_since(event: dict[str, Any], since: float | None) -> bool:
    return since is not None and (event.get("ts") or 0) >= since


__all__ = ["TurnReport", "cost_of", "run_turn"]
