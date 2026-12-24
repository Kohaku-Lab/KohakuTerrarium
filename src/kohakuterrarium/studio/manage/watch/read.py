"""Turn the state a session is in into news for a manager."""

from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.studio.manage.look import cut, live_exchanges
from kohakuterrarium.studio.manage.targets import (
    main_creature,
    members,
    running,
    session_name,
)
from kohakuterrarium.terrarium.service.direct import open_questions_of

AT_REST = frozenset({"idle", "completed", "interrupted", "stopped", "failed"})


def _end(turn: dict[str, Any]) -> tuple[int, str | None]:
    """What tells one end of a creature's turns from another."""
    return turn.get("number") or 0, turn.get("ended_at")


@dataclass
class Baseline:
    """What has been told: the last end of every creature, and its questions."""

    ended: dict[str, tuple[int, str | None] | None] = field(default_factory=dict)
    asked: dict[str, set[str]] = field(default_factory=dict)

    def take(self, creatures: list[Any]) -> None:
        """Take the present state as told."""
        for creature in creatures:
            turn = creature.turn_status() or {}
            self.ended[creature.creature_id] = _end(turn)


def read_session(
    service: Any, session_id: str, told: Baseline, quote: int
) -> list[dict[str, Any]]:
    """What is new in a session: a question, a failure, or that everybody rests.

    ``wake`` in an entry says whether it is a reason to wake up. What the user
    interrupted is not.
    """
    news, ended, resting = [], [], True
    word = session_name(service, session_id)
    title = running(service).get(session_id, "")
    for creature in members(service, session_id):
        turn = creature.turn_status() or {}
        key = creature.creature_id
        about = {"session": word, "title": title, "creature": creature.name}
        before, told.asked[key] = told.asked.get(key, set()), set()
        for question in open_questions_of(creature):
            if question.is_approval:
                continue
            told.asked[key].add(question.id)
            if question.id not in before:
                choices = [str(c.get("label") or c.get("id")) for c in question.choices]
                news.append(
                    {
                        "kind": "asks",
                        "wake": True,
                        **about,
                        "text": cut(question.text, quote),
                        "question": question.id,
                        "choices": choices,
                    }
                )
        state = turn.get("state")
        if state not in AT_REST:
            resting = False
        elif turn.get("ended_at") and _end(turn) != told.ended.get(key):
            ended.append((creature, state, about))
        else:
            told.ended.setdefault(key, None)

    failed = [entry for entry in ended if entry[1] == "failed"]
    for creature, _, about in failed:
        told.ended[creature.creature_id] = _end(creature.turn_status())
        news.append({"kind": "failed", "wake": True, **about, "text": ""})
    ended = [entry for entry in ended if entry[1] != "failed"]
    if not resting or not ended:
        return news
    for creature, _, _ in ended:
        told.ended[creature.creature_id] = _end(creature.turn_status())
    main = main_creature(service, session_id)
    speaker, state, about = next((e for e in ended if e[0] is main), ended[-1])
    finished = [entry for entry in ended if entry[1] == "completed"]
    last = live_exchanges(speaker, 1)
    news.append(
        {
            "kind": "ended" if finished else "interrupted",
            "wake": bool(finished),
            **about,
            "text": cut(last[-1]["reply"] if last else "", quote),
        }
    )
    return news


__all__ = ["AT_REST", "Baseline", "read_session"]
