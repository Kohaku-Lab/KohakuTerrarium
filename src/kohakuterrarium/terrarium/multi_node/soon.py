"""The one way to ask several machines: what is known at once, late answers after it.

A machine that is late is there with what it said last. When its answer comes,
``service.on_machines`` is told, and who shows it reads again. That is for what is shown.

Who decides something, or says that a thing is not there, needs what a machine says now:
they name it (``list_creatures(nodes=...)``), or ask it by itself, and wait.
"""

import asyncio
from collections.abc import Awaitable, Callable, Collection, Hashable, Iterable
from dataclasses import dataclass, field
from functools import partial
from typing import TYPE_CHECKING, Any

from kohakuterrarium.terrarium.multi_node.asking import ask_each
from kohakuterrarium.terrarium.multi_node.late import NotYetError, Said
from kohakuterrarium.terrarium.multi_node.names import graph_homes
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.multi_node.taking import (
    ListBegun,
    begin_list,
    take_in,
)
from kohakuterrarium.utils.timing.found_at import found_at

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.service.dto import CreatureInfo

# A machine, what it is asked, and the request.
Question = tuple[str, Hashable, Callable[[], Awaitable[Any]]]


async def ask_soon(
    service: Any, questions: Iterable[Question]
) -> list[tuple[str, Any]]:
    """Ask machines at once; each comes with its answer, or why there is none.

    The answer of a late one is what it said last to the same question, and
    :class:`NotYetError` when it never did.
    """
    return [
        (node, one.value if isinstance(one, Said) else one)
        for node, one in await say_soon(service, questions)
    ]


async def say_soon(
    service: Any, questions: Iterable[Question]
) -> list[tuple[str, Any]]:
    """As :func:`ask_soon`, with each answer as it was ``Said``."""
    late, at = record_of(service).late, asyncio.get_running_loop().time()

    def came_late(_answer: Any, is_news: bool) -> None:
        if is_news:
            tell_shown(service)

    answers = await ask_each(
        (node, late.soon(node, what, request, came_late))
        for node, what, request in questions
    )
    _tell_of_older(answers, at)
    return answers


def _tell_of_older(answers: Iterable[tuple[str, Any]], at: float) -> None:
    """Say so when a machine gave no answer to what was asked ``at`` that time."""
    for _node, said in answers:
        if not isinstance(said, Said) or said.is_kept or said.asked < at:
            found_at()


@dataclass(frozen=True)
class _Listed:
    """The creatures of a machine, and what was known when it was asked for them."""

    creatures: tuple["CreatureInfo", ...]
    begun: ListBegun = field(compare=False)


async def list_soon(
    service: Any, *, nodes: Collection[str] | None = None
) -> tuple[tuple["CreatureInfo", ...], set[str]]:
    """The creatures of the machines, and which of these said it before they were asked.

    ``nodes`` names the ones to ask; without it everybody is.
    """
    if not hasattr(service, "_remotes"):
        return tuple(await service.list_creatures()), set()
    record, now = record_of(service), begin_list(service)
    at = asyncio.get_running_loop().time()
    asked = {
        node: remote
        for node, remote in service._remotes.items()
        if nodes is None or node in nodes
    }

    async def ask(node: str) -> _Listed:
        begun = begin_list(service)
        return _Listed(await asked[node].list_creatures(), begun)

    def answer_of(node: str, answer: Any) -> tuple[str, Any, Any, ListBegun]:
        if isinstance(answer, _Listed):
            return node, asked[node], answer.creatures, answer.begun
        return node, asked[node], answer, now

    def came_late(node: str, answer: Any, is_news: bool) -> None:
        take_in(service, [answer_of(node, answer)])
        if is_news:
            tell_shown(service)

    answers = await ask_each(
        (
            node,
            record.late.soon(
                node, "creatures", partial(ask, node), partial(came_late, node)
            ),
        )
        for node in asked
    )
    _tell_of_older(answers, at)
    new, known, old = [], set(), set()
    for node, said in answers:
        if isinstance(said, Said) and not said.is_kept:
            new.append(answer_of(node, said.value))
            if said.asked < at:
                old.add(node)
        elif isinstance(said, (Said, NotYetError)):
            known.add(node)
        else:
            new.append(answer_of(node, said))
    found, homes = list(take_in(service, new)), graph_homes(service)
    for node in known:
        there = record.creatures.get(node, ())
        found.extend(one for one in there if homes.get(one.graph_id) == node)
    return tuple(found), old | known


async def list_until(
    service: Any,
    is_there: Callable[[tuple["CreatureInfo", ...]], bool],
    among: Collection[str] | None = None,
) -> tuple["CreatureInfo", ...]:
    """The creatures of the machines, for somebody who looks for one of them.

    When it is not there, the late machines are waited for, or those ``among`` which it
    must be.
    """
    found, old = await list_soon(service)
    if is_there(found) or not old:
        return found
    waited = old - service._unanswered.keys()
    waited = waited if among is None else waited & set(among)
    return await list_again(service, found, waited) if waited else found


async def list_again(
    service: Any, found: Iterable["CreatureInfo"], nodes: Collection[str]
) -> tuple["CreatureInfo", ...]:
    """``found``, with what these machines run now for what was known of them.

    Of one that gives no answer that stays.
    """
    record = record_of(service)

    def known(there: Collection[str]) -> tuple["CreatureInfo", ...]:
        return tuple(one for n in there for one in record.creatures.get(n, ()))

    before = {one.creature_id for one in known(nodes)}
    now = await service.list_creatures(nodes=nodes)
    silent = known(set(nodes) & service._unanswered.keys())
    others = (one for one in found if one.creature_id not in before)
    return tuple({o.creature_id: o for o in (*others, *silent, *now)}.values())


async def list_now(
    service: Any, nodes: Collection[str], needed: Collection[str]
) -> tuple["CreatureInfo", ...]:
    """What these machines run after a change; of one that is late what is known.

    Those ``needed`` are waited for.
    """
    waited, others = set(nodes) & set(needed), set(nodes) - set(needed)
    await ask_each(
        [
            ("needed", service.list_creatures(nodes=waited)),
            ("others", list_soon(service, nodes=others)),
        ]
    )
    record = record_of(service)
    return tuple(one for node in nodes for one in record.creatures.get(node, ()))


def known_last(service: Any) -> set[str]:
    """The connected machines whose creatures are shown as they were known last.

    They do not answer, or are late and said nothing for a while.
    """
    unanswered = getattr(service, "unanswered_nodes", None)
    if unanswered is None:
        return set()
    late = record_of(service).late
    return set(unanswered()) | {
        n for n in service.connected_nodes() if late.is_behind(n)
    }


def tell_shown(service: Any) -> None:
    """Have whoever shows the machines read again."""
    for tell in tuple(getattr(service, "on_machines", ())):
        tell()


__all__ = [
    "ask_soon",
    "known_last",
    "list_again",
    "list_now",
    "list_soon",
    "list_until",
    "say_soon",
    "tell_shown",
]
