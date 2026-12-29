"""What the managers of one KT have in hand, for one of them."""

from collections.abc import Iterable
from typing import Any

from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.manage.letters import house
from kohakuterrarium.studio.manage.look import cut
from kohakuterrarium.studio.manage.record.work import WorkItem
from kohakuterrarium.studio.manage.views import SessionView, sessions

KINDS = {"gems": "gem", "symbionts": "symbiont"}
SHOWN = 4
WORDS = 80


async def in_hand(service: Any, own: str) -> list[str]:
    """One line for each manager but ``own`` that has open work or a session at work."""
    engine = as_engine(service)
    houses = [one for kind in KINDS if (one := house(engine, kind)) is not None]
    others = [
        (one.kind, manager)
        for one in houses
        for manager in one.everyone()
        if manager.name != own
    ]
    if not others:
        return []
    views = await sessions(service)
    lines = []
    for kind, manager in others:
        begun = [v for v in views if _is_begun_by(v, KINDS[kind], manager)]
        if said := _in_words(manager.folder.work.open(), begun):
            lines.append(f"- {manager.name}: {'; '.join(said)}")
    return lines


def _is_begun_by(view: SessionView, kind: str, manager: Any) -> bool:
    """Whether the manager started the session for some work; its own is none."""
    by = view.started_by
    if any(one.id == manager.creature_id for one in view.members):
        return False
    return (by.get("kind"), by.get("id")) == (kind, manager.id)


def _in_words(items: Iterable[WorkItem], begun: Iterable[SessionView]) -> list[str]:
    said, named = [], set()
    for item in items:
        if item.state == "idea":
            continue
        where = f" (session {item.session})" if item.session else ""
        said.append(cut(item.what, WORDS) + where)
        named.add(item.session)
    said += [
        f'session {view.word} "{cut(view.title, WORDS)}"'
        for view in begun
        if view.word not in named
    ]
    more = len(said) - SHOWN
    return [*said[-SHOWN:], f"and {more} more"] if more > 0 else said


__all__ = ["in_hand"]
