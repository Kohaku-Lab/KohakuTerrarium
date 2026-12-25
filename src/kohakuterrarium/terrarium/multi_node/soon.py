"""The one way to ask several machines: what is known at once, late answers after it.

A machine that is late is there with what it said last. When its answer comes,
``service.on_machines`` is told, and who shows it reads again. Whoever cannot do without
a machine names it (``list_creatures(nodes=...)``) and waits for that one alone.
"""

from collections.abc import Awaitable, Callable, Collection, Hashable, Iterable
from functools import partial
from typing import TYPE_CHECKING, Any

from kohakuterrarium.terrarium.multi_node.asking import ask_each
from kohakuterrarium.terrarium.multi_node.late import NotYetError, Said
from kohakuterrarium.terrarium.multi_node.names import graph_homes
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.multi_node.taking import begin_list, take_in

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
    late = record_of(service).late

    def came_late(_answer: Any, is_news: bool) -> None:
        if is_news:
            _tell(service)

    answers = await ask_each(
        (node, late.soon(node, what, request, came_late))
        for node, what, request in questions
    )
    return [
        (node, one.value if isinstance(one, Said) else one) for node, one in answers
    ]


async def list_soon(
    service: Any, *, nodes: Collection[str] | None = None
) -> tuple[tuple["CreatureInfo", ...], set[str]]:
    """The creatures of the machines, and which of these are listed as known last.

    ``nodes`` names the ones to ask; without it everybody is.
    """
    if not hasattr(service, "_remotes"):
        return tuple(await service.list_creatures()), set()
    record, now, begun = record_of(service), begin_list(service), {}
    asked = {
        node: remote
        for node, remote in service._remotes.items()
        if nodes is None or node in nodes
    }

    async def ask(node: str) -> Any:
        begun[node] = begin_list(service)
        return await asked[node].list_creatures()

    def came_late(node: str, answer: Any, is_news: bool) -> None:
        take_in(service, begun[node], [(node, asked[node], answer)])
        if is_news:
            _tell(service)

    answers = await ask_each(
        (
            node,
            record.late.soon(
                node, "creatures", partial(ask, node), partial(came_late, node)
            ),
        )
        for node in asked
    )
    new, old = [], set()
    for node, answer in answers:
        if (
            isinstance(answer, NotYetError)
            or isinstance(answer, Said)
            and not answer.is_new
        ):
            old.add(node)
        else:
            value = answer.value if isinstance(answer, Said) else answer
            new.append((node, asked[node], value))
    found, homes = list(take_in(service, now, new)), graph_homes(service)
    for node in old:
        known = record.creatures.get(node, ())
        found.extend(one for one in known if homes.get(one.graph_id) == node)
    return tuple(found), old


async def list_until(
    service: Any, is_there: Callable[[tuple["CreatureInfo", ...]], bool]
) -> tuple["CreatureInfo", ...]:
    """The creatures of the machines, for somebody who looks for one of them.

    When it is not among them, the machines that never said what they run are waited
    for; the others would have named it.
    """
    found = await service.list_creatures()
    if is_there(found) or not hasattr(service, "_remotes"):
        return found
    untold = (
        service._remotes.keys() - record_of(service).listed - service._unanswered.keys()
    )
    if untold:
        found = (*found, *await service.list_creatures(nodes=untold))
    return found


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


def _tell(service: Any) -> None:
    for tell in tuple(getattr(service, "on_machines", ())):
        tell()


__all__ = ["ask_soon", "known_last", "list_now", "list_soon", "list_until"]
