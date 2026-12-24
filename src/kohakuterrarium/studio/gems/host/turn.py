"""One wake of a Gem as a turn of its creature, and what came of it."""

from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.core.events import EventNotice, EventType, TriggerEvent
from kohakuterrarium.core.ways import ALONG
from kohakuterrarium.llm.cost import add_cost
from kohakuterrarium.llm.message import TextPart, content_part_from_dict
from kohakuterrarium.studio.gems.talk.reasons import why
from kohakuterrarium.studio.manage.afar.rows import live_exchanges
from kohakuterrarium.studio.manage.look import cut
from kohakuterrarium.utils.refusal import Refusal

SAID_CHARS = 2000
# Tools that change files; the tools of a Gem note themselves what they did.
CHANGING = frozenset({"write", "edit", "multi_edit", "notebook_edit"})


@dataclass
class TurnReport:
    """How a wake went; ``outcome`` is done, failed or interrupted."""

    outcome: str = "done"
    error: str = ""
    said: str = ""
    calls: int = 0
    changed: bool = False
    tokens_in: int = 0
    tokens_cached: int = 0
    tokens_out: int = 0
    # The fields of ``llm.cost``; empty where nobody worked them out.
    cost: dict[str, float] = field(default_factory=dict)


async def run_turn(
    creature: Any,
    store: Any,
    text: str,
    reasons: list[str],
    pictures: list[dict[str, Any]],
    ways: list[dict[str, Any]],
) -> TurnReport:
    """Give ``text`` to the creature as an event of a timer and wait for its turn.

    ``pictures`` are parts of a message that belong to it, ``ways`` those of the
    letters in it.
    """
    report = TurnReport()

    def count(_key: str, event: dict[str, Any]) -> None:
        match event.get("type"):
            case "tool_call":
                report.calls += 1
                report.changed |= event.get("name") in CHANGING
            case "turn_token_usage":
                report.tokens_in += event.get("prompt_tokens") or 0
                report.tokens_cached += event.get("cached_tokens") or 0
                report.tokens_out += event.get("completion_tokens") or 0
                add_cost(report.cost, event)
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
        },
    )
    store.subscribe(count)
    try:
        await agent.inject_event(event)
    finally:
        store.unsubscribe(count)
    state = (creature.turn_status() or {}).get("state")
    if state == "failed":
        report.outcome = "failed"
        report.error = report.error or "the turn failed"
    else:
        report.outcome = "interrupted" if state == "interrupted" else "done"
        report.error = ""
    last = live_exchanges(creature, 1)
    if last and report.outcome == "done":
        report.said = last[-1]["reply"][:SAID_CHARS]
    return report


def cost_of(store: Any, agent: str, turns: list[int]) -> TurnReport:
    """What these turns of a creature cost, as its session has recorded them."""
    report, calls = TurnReport(), store.event_digest(agent).tally.turns
    for turn in turns:
        used = store.get_turn_rollup(agent, turn) or {}
        report.tokens_in += used.get("tokens_in") or 0
        report.tokens_cached += used.get("tokens_cached") or 0
        report.tokens_out += used.get("tokens_out") or 0
        add_cost(report.cost, used)
        with store.digest_lock:
            report.calls += calls[turn][1] if turn in calls else 0
    return report


__all__ = ["TurnReport", "cost_of", "run_turn"]
