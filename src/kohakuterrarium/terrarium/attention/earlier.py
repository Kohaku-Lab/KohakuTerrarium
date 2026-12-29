"""Giving a new listener of a channel what was said there before and is still open.

Open is what nobody answered and what was meant for nobody else. A message that calls the
new listener is read at once, the others with its next turn.
"""

from collections.abc import Iterable
from contextlib import nullcontext
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.channel import plain_text
from kohakuterrarium.core.events import LATER
from kohakuterrarium.modules.trigger.channel import ChannelTrigger
from kohakuterrarium.session.history.speaker import USER_NAMES
from kohakuterrarium.terrarium.attention.named import EVERYBODY, names_in
from kohakuterrarium.terrarium.attention.outside import OUTSIDE
from kohakuterrarium.terrarium.attention.rule import ALL
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.session.reading import readable_store

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium

HOW_TO_READ = "read them with {way}"
OF_GROUP = "`group_channel`, action `read`"
BEFORE = "Said before you joined."
# How many of the last messages are looked at, and how many are given that call nobody.
LOOK_BACK = 200
MOST = 20


@dataclass
class Joining:
    """What is known of a creature that will listen to a channel next.

    ``rows`` is what other machines recorded there, ``None`` when nobody asked them.
    ``task_follows``: its first task comes right after, and is to open the turn.
    """

    rows: list[dict[str, Any]] | None = None
    task_follows: bool = False


def will_join(
    creature: Any,
    channel: str,
    *,
    rows: list[dict[str, Any]] | None = None,
    task_follows: bool = False,
) -> None:
    """Note for :func:`give_earlier` what only the one that wires ``creature`` knows."""
    joining = creature.joining.setdefault(channel, Joining())
    joining.rows = rows if rows is not None else joining.rows
    joining.task_follows = joining.task_follows or task_follows


def give_earlier(engine: "Terrarium", creature: Any, channel: str) -> None:
    """Give ``creature``, which listens to ``channel`` from now on, what is open there."""
    joining = creature.joining.pop(channel, None) or Joining()
    trigger = creature.agent.trigger_manager._triggers.get(
        f"channel_{record_key(creature)}_{channel}"
    )
    if not isinstance(trigger, ChannelTrigger):
        return
    count, rows = _recorded(engine, creature.graph_id, channel)
    if joining.rows is not None:
        rows = _joined(rows, joining.rows)
        count = max(count, len(rows))

    ways = creature.own_ways
    how = HOW_TO_READ.format(way=ways.reads(channel) if ways else OF_GROUP)

    def note() -> str:
        # Another machine may have more than is recorded here.
        if joining.rows is None and _is_shared(engine, creature.graph_id, channel):
            return f"The channel may have earlier messages; {how}."
        if not count:
            return ""
        return f"Earlier messages in the channel: {count}; {how}."

    def first_note() -> str:
        return f"({said})" if (said := note()) else ""

    desk = getattr(creature.agent, "reads_later", None)
    can_read = desk is not None and creature.is_running
    given = _open_to(engine, creature, channel, rows) if can_read else []
    events = []
    for row, calls_it in given:
        more = f" {note()}" if not events and count > len(given) else ""
        trigger.first_note = lambda more=more: f"({BEFORE}{more})"
        event = trigger.recorded_event(row)
        event.context[LATER] = joining.task_follows or not calls_it
        events.append(event)
    if not events:
        trigger.first_note = first_note
        return
    # What waits already goes on to be read by its own time.
    with nullcontext() if desk.will_read else desk.rest():
        for event in events:
            creature.agent.post_event(event)


def _is_shared(engine: "Terrarium", graph_id: str, channel: str) -> bool:
    """Whether another machine has the channel too."""
    adapter = getattr(engine, "_broadcast_adapter", None)
    links = adapter.links_of(graph_id) if adapter is not None else {}
    return any(channel in shared for shared in links.values())


def _recorded(
    engine: "Terrarium", graph_id: str, channel: str
) -> tuple[int, list[dict[str, Any]]]:
    """How many messages this machine has of a channel, and the last of them."""
    store = readable_store(engine, graph_id)
    if store is not None:
        rows, _, _ = store.read_channel_messages(channel, LOOK_BACK)
        return len(store.get_channel_message_keys(channel)), rows
    history = engine._environments[graph_id].shared_channels.get(channel).history
    return len(history), [
        {**one.fields(), "metadata": one.metadata, "ts": one.timestamp.timestamp()}
        for one in history
    ]


def _joined(*histories: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each message of several records once, oldest first."""
    by_id = {row.get("message_id"): row for rows in histories for row in rows}
    return sorted(by_id.values(), key=lambda row: row.get("ts") or 0)[-LOOK_BACK:]


def _names_of(creature: Any) -> set[str]:
    ids = (creature.creature_id, *creature.former_ids)
    return {creature.name, record_key(creature), *creature.former_names, *ids}


def _open_to(
    engine: "Terrarium", creature: Any, channel: str, rows: list[dict[str, Any]]
) -> list[tuple[dict[str, Any], bool]]:
    """The messages of ``rows`` that are open to ``creature``, and which call it.

    What it heard before it left the channel, or answered itself, it knows.
    """
    ids = {creature.creature_id, *creature.former_ids}
    names = _names_of(creature)
    members = [one for one in engine._creatures.values() if one is not creature]
    others = set(USER_NAMES).union(
        *(_names_of(one) for one in members if one.graph_id == creature.graph_id)
    )
    left = creature.left_channels.get(channel, 0)
    known = (
        place
        for place, row in enumerate(rows, 1)
        if row.get("sender_id") in ids or (row.get("ts") or 0) <= left
    )
    answered = {row["reply_to"] for row in rows if row.get("reply_to")}
    found: list[tuple[dict[str, Any], bool]] = []
    for row in rows[max(known, default=0) :]:
        if row.get("message_id") in answered:
            continue
        text = plain_text(row.get("content") or "")
        called = names_in(text, names | others)[0] - {EVERYBODY}
        calls_it = (
            bool(called & names) or (row.get("quote") or {}).get("sender_id") in ids
        )
        marked = (row.get("attention") or {}).get("named")
        for_others = bool(called) or (bool(marked) and marked != ALL)
        # What the user and somebody outside say to each other is for nobody here.
        for_others = for_others or OUTSIDE in (row.get("attention") or {})
        if calls_it or not (row.get("reply_to") or for_others):
            found.append((row, calls_it))
    uncalled = [row for row, calls_it in found if not calls_it]
    too_old = {id(row) for row in uncalled[:-MOST]}
    return [(row, calls_it) for row, calls_it in found if id(row) not in too_old]


__all__ = ["LOOK_BACK", "Joining", "give_earlier", "will_join"]
