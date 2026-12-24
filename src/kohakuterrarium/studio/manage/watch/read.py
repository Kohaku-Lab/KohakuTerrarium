"""Turn the state a session is in into news for a manager."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.studio.manage.look import cut
from kohakuterrarium.studio.manage.views import Member, SessionView

AT_REST = frozenset({"idle", "completed", "interrupted", "stopped", "failed"})


def _end(turn: dict[str, Any]) -> tuple[int, str | None]:
    """What tells one end of a creature's turns from another."""
    return turn.get("number") or 0, turn.get("ended_at")


@dataclass
class Baseline:
    """What has been told: the last end of every creature, and its questions."""

    ended: dict[str, tuple[int, str | None] | None] = field(default_factory=dict)
    asked: dict[str, list[str]] = field(default_factory=dict)

    def take(self, members: Iterable[Member]) -> None:
        """Take the present state as told."""
        for member in members:
            self.ended[member.id] = _end(member.turn)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Baseline":
        ended = {key: end and tuple(end) for key, end in data["ended"].items()}
        asked = {
            key: [ids] if isinstance(ids, str) else list(ids)
            for key, ids in data["asked"].items()
        }
        return cls(ended, asked)

    def to_dict(self) -> dict[str, Any]:
        ended = {key: end and list(end) for key, end in self.ended.items()}
        return {"ended": ended, "asked": dict(self.asked)}


def read_session(view: SessionView, told: Baseline, quote: int) -> list[dict[str, Any]]:
    """What is new in a session: a question, a failure, or that everybody rests.

    ``wake`` in an entry says whether it is a reason to wake up. What the user
    interrupted is not. Creatures whose machine is away are left out.
    """
    news, ended, resting = [], [], True
    for member in view.members:
        if member.away:
            continue
        turn, key = member.turn, member.id
        about = {"session": view.word, "title": view.title, "creature": member.name}
        before, told.asked[key] = told.asked.get(key, ()), []
        for question in member.questions:
            if question.is_approval:
                continue
            told.asked[key].append(question.id)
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
                        **({"for_user": True} if question.for_user else {}),
                    }
                )
        state = turn.get("state")
        if state not in AT_REST or member.waits:
            resting = False
        elif turn.get("ended_at") and _end(turn) != told.ended.get(key):
            ended.append((member, state, about))
        else:
            told.ended.setdefault(key, None)

    failed = [entry for entry in ended if entry[1] == "failed"]
    for member, _, about in failed:
        told.ended[member.id] = _end(member.turn)
        news.append({"kind": "failed", "wake": True, **about, "text": ""})
    ended = [entry for entry in ended if entry[1] != "failed"]
    if not resting or not ended:
        return news
    for member, _, _ in ended:
        told.ended[member.id] = _end(member.turn)
    lead = view.lead
    speaker, state, about = next((e for e in ended if e[0] is lead), ended[-1])
    finished = [entry for entry in ended if entry[1] == "completed"]
    last = speaker.exchanges(1)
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
