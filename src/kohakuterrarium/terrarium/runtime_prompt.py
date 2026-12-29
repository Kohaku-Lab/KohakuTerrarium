"""Runtime group-prompt — keeps each creature's system prompt in sync
with the live wiring it has access to.

The block lives at the Terrarium layer so every engine mutation path refreshes
the prompt consistently.

Sentinel-bounded by ``<!-- runtime-graph -->`` ... ``<!-- /runtime-graph -->``
so repeated refreshes replace the previous block instead of stacking.

It is composed when a creature joins and before each of its requests, in every engine;
an engine that is attached also follows what changes in between.

The block has a section for each thing that changes by itself, so that a change
repeats no other:

- ``## The graph``: what a graph is and how its creatures reach each other; also for a
  creature alone that can spawn others, unless its prompt was replaced or the context of
  its model is small
- ``## Working with the group``: what holds in every group, and the tags of arrivals
- ``## Your place in the group``: the name every other creature reads for the caller
  (``— privileged`` suffix when applicable), its id where that differs, the channels
  it listens to and sends on (all if privileged), and its output wires
- ``## Your team``: whom it may change and how far its team may grow

What the descriptions of the group tools say is not repeated here.
"""

import asyncio
from collections.abc import AsyncIterator
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.agent.prompt.sizes import tokens_of
from kohakuterrarium.core.tools.gate import is_tool_visible
from kohakuterrarium.llm.room import room_of
from kohakuterrarium.prompt.framework_hints import (
    HINT_GROUP_GROWTH,
    HINT_GROUP_MODEL,
    get_framework_hint,
    graph_block,
    is_default_hint,
    team_block,
)
from kohakuterrarium.prompt.sections import Section
from kohakuterrarium.terrarium.creature.naming import find_called, graph_members
from kohakuterrarium.terrarium.events import EventKind
from kohakuterrarium.terrarium.graph.ownership import children_of, kin_elsewhere
from kohakuterrarium.terrarium.spawn.budget import child_limit, spawn_limit
from kohakuterrarium.terrarium.tools.context import GroupContext
from kohakuterrarium.terrarium.tools.group import SPAWN_TOOL_NAME
from kohakuterrarium.terrarium.tools.permission import sendable_channels
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.creature.host import Creature
    from kohakuterrarium.terrarium.engine.engine import Terrarium

logger = get_logger(__name__)

_BEGIN = "<!-- runtime-graph -->"
_END = "<!-- /runtime-graph -->"
_OWNER = "runtime-graph"

_ARRIVALS = (
    "Arrivals are tagged `[direct from <sender>]`, `[output-wire from <sender>]` or "
    "`[Channel '<name>' from <sender>, id <id>]`; to answer a channel message, pass "
    "its id as `reply_to`."
)

# For a creature alone the graph takes at most this part of the opening of a small context.
_OPENING_SHARE = 16

_REFRESH_DEBOUNCE_SEC = 0.1
_REFRESH_KINDS = {
    EventKind.CREATURE_ADDED,
    EventKind.CREATURE_STARTED,
    EventKind.CREATURE_STOPPED,
    EventKind.TOPOLOGY_CHANGED,
    EventKind.OUTPUT_WIRE_ADDED,
    EventKind.OUTPUT_WIRE_REMOVED,
    EventKind.PARENT_LINK_CHANGED,
}


class RuntimeGraphPrompt:
    """Subscribes to engine events and refreshes every affected
    creature's runtime-graph system-prompt block.
    """

    def __init__(self, engine: "Terrarium") -> None:
        self._engine = engine
        self._task: asyncio.Task | None = None
        self._pending: dict[str, asyncio.Handle] = {}
        self._attached = False

    def attach(self) -> None:
        """Write the section of every creature there is, and keep it up to date from now on.

        Idempotent.
        """
        if self._attached and self._task is not None and not self._task.done():
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        self._attached = True
        self._task = loop.create_task(self._run(self._engine.subscribe()))
        for creature_id in list(self._engine._creatures):
            self._do_refresh(creature_id)

    def detach(self) -> None:
        """Stop the listener and cancel pending refreshes."""
        self._attached = False
        if self._task is not None and not self._task.done():
            self._task.cancel()
            self._task = None
        for handle in list(self._pending.values()):
            handle.cancel()
        self._pending.clear()

    async def _run(self, events: AsyncIterator[Any]) -> None:
        try:
            async for ev in events:
                if not self._attached:
                    break
                if ev.kind not in _REFRESH_KINDS:
                    continue
                self._schedule_refresh_for_event(ev)
        except asyncio.CancelledError:
            pass
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("RuntimeGraphPrompt listener crashed", error=str(exc))

    def follow(self, creature: "Creature") -> None:
        """Write the section of ``creature``, and have its agent ask for it before each request.

        A turn may start sooner than the refresh that follows an event.
        """
        sources = getattr(creature.agent, "prompt_sources", None)
        if sources is not None:
            sources[_OWNER] = lambda: self._section_now(creature.creature_id)
            self._do_refresh(creature.creature_id)

    def _section_now(self, creature_id: str) -> str | None:
        creature = self._engine._creatures.get(creature_id)
        if creature is None or self._engine._shutting_down:
            return None
        try:
            return _marked(build_runtime_graph_section(self._engine, creature))
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning(
                "runtime-graph section failed", creature_id=creature_id, error=str(exc)
            )
            return None

    def _schedule_refresh_for_event(self, ev: Any) -> None:
        target_ids: set[str] = set()
        if ev.creature_id:
            target_ids.add(ev.creature_id)
        if ev.graph_id:
            graph = self._engine._topology.graphs.get(ev.graph_id)
            if graph is not None:
                target_ids.update(graph.creature_ids)
        if ev.kind == EventKind.TOPOLOGY_CHANGED:
            payload = ev.payload or {}
            for gid in list(payload.get("old_graph_ids", [])) + list(
                payload.get("new_graph_ids", [])
            ):
                graph = self._engine._topology.graphs.get(gid)
                if graph is not None:
                    target_ids.update(graph.creature_ids)
            target_ids.update(payload.get("affected", []))
        if ev.kind == EventKind.PARENT_LINK_CHANGED:
            payload = ev.payload or {}
            parent = payload.get("parent")
            if parent:
                target_ids.add(parent)
        for cid in target_ids:
            self._schedule_refresh(cid)

    def name_changed(self, graph_id: str) -> None:
        """A creature of the graph is called something else from now on."""
        graph = self._engine._topology.graphs.get(graph_id)
        if graph is None or not self._attached:
            return
        for creature_id in graph.creature_ids:
            self._schedule_refresh(creature_id)

    def _schedule_refresh(self, creature_id: str) -> None:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        existing = self._pending.pop(creature_id, None)
        if existing is not None:
            existing.cancel()
        handle = loop.call_later(
            _REFRESH_DEBOUNCE_SEC,
            self._do_refresh,
            creature_id,
        )
        self._pending[creature_id] = handle

    def _do_refresh(self, creature_id: str) -> None:
        self._pending.pop(creature_id, None)
        creature = self._engine._creatures.get(creature_id)
        if creature is None:
            return
        try:
            section = _marked(build_runtime_graph_section(self._engine, creature))
            if not creature.agent.has_system_prompt_section(_OWNER, section):
                creature.agent.set_system_prompt_section(_OWNER, section)
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning(
                "runtime-graph refresh failed",
                creature_id=creature_id,
                error=str(exc),
                exc_info=True,
            )

    async def refresh_creature(self, creature: "Creature") -> None:
        """Refresh the runtime-graph block for ``creature`` immediately.

        Bypasses the 100 ms debounce — used by tests and explicit prompt
        recomputation. ``async`` so callers can ``await`` consistently
        even though the body is synchronous today.
        """
        section = build_runtime_graph_section(self._engine, creature)
        apply_managed_section(creature.agent, section)


# ---------------------------------------------------------------------------
# block builder
# ---------------------------------------------------------------------------


def build_runtime_graph_section(engine: "Terrarium", creature: "Creature") -> str:
    """Render the runtime-graph block for ``creature``."""
    graph = engine._topology.graphs.get(creature.graph_id)
    if graph is None:
        return ""

    listens = sorted(creature.listen_channels)
    sends = sorted(sendable_channels(GroupContext(engine, creature, graph)))

    output_in: list[str] = []
    output_out: list[str] = []
    self_id = getattr(creature.agent, "_creature_id", creature.creature_id)
    members = graph_members(engine, creature.graph_id)
    names = {member.creature_id: member.name for member in members}
    for other_cid in sorted(graph.creature_ids):
        other_creature = engine._creatures.get(other_cid)
        if other_creature is None:
            continue
        agent_cfg = getattr(other_creature.agent, "config", None)
        wiring_entries = (
            getattr(agent_cfg, "output_wiring", None) if agent_cfg else None
        ) or []
        for entry in wiring_entries:
            target = getattr(entry, "to", "")
            if target == self_id or find_called(members, target) is creature:
                if other_cid != creature.creature_id:
                    output_in.append(other_creature.name)
    own_cfg = getattr(creature.agent, "config", None)
    own_entries = (getattr(own_cfg, "output_wiring", None) if own_cfg else None) or []
    for entry in own_entries:
        target = getattr(entry, "to", "")
        if target == "root" or target in graph.creature_ids:
            output_out.append(names.get(target, target))

    team = _build_team_block(engine, creature, graph)
    grouped = len(graph.creature_ids) > 1 or kin_elsewhere(engine, creature.creature_id)
    model = get_framework_hint(HINT_GROUP_MODEL, _hint_overrides(creature)) or ""
    picture = ""
    can_spawn = _can_spawn(creature)
    if is_default_hint(HINT_GROUP_MODEL, model):
        picture = graph_block(may_spawn=can_spawn)
    if not (listens or sends or output_in or output_out or grouped):
        replaced = getattr(creature.agent, "prompt_is_replaced", False)
        wanted = can_spawn and not replaced and _has_room(creature, picture)
        return picture if wanted else ""

    privileged_suffix = " — privileged" if creature.is_privileged else ""

    own_id = (
        ""
        if creature.name == creature.creature_id
        else f" Your id is `{creature.creature_id}`."
    )
    lines = [
        *([picture, ""] if picture else []),
        "\n".join([model.strip(), _ARRIVALS]).strip(),
        "",
        "## Your place in the group",
        "",
        f"You are `{creature.name}`{privileged_suffix}.{own_id}",
        "",
    ]
    if listens:
        lines.append("Listening to:")
        for n in listens:
            desc = graph.channels[n].description if n in graph.channels else ""
            suffix = f" — {desc}" if desc else ""
            lines.append(f"- `{n}`{suffix}")
        lines.append("")
    if sends:
        lines.append(
            "You may send on every channel of the group:"
            if creature.is_privileged
            else "Sending to:"
        )
        for n in sends:
            told = n in listens or n not in graph.channels
            desc = "" if told else graph.channels[n].description
            suffix = f" — {desc}" if desc else ""
            lines.append(f"- `{n}`{suffix}")
        lines.append("")
    if output_in or output_out:
        lines.append("Output wires:")
        if output_in:
            lines.append(f"- inbound from: {', '.join(sorted(set(output_in)))}")
        if output_out:
            lines.append(f"- outbound to: {', '.join(sorted(set(output_out)))}")
        lines.append("")
    if team:
        lines.extend(["", team])
    text = "\n".join(lines).rstrip()
    return creature.own_ways.fitted(text) if creature.own_ways else text


def _has_room(creature: "Creature", text: str) -> bool:
    """Whether ``text`` takes little of what the model has room for before a conversation."""
    room = room_of(getattr(creature.agent, "llm", None))
    if not room.small:
        return True
    return tokens_of([Section(_OWNER, text)]) <= room.opening // _OPENING_SHARE


def _can_spawn(creature: "Creature") -> bool:
    """Whether the model of ``creature`` may call the tool that spawns another."""
    agent = creature.agent
    get_tool = getattr(getattr(agent, "registry", None), "get_tool", None)
    if not callable(get_tool) or get_tool(SPAWN_TOOL_NAME) is None:
        return False
    catalog = getattr(agent, "_visible_catalog", None)
    # One put aside for a small context counts: what is put aside depends on the prompt.
    return is_tool_visible(
        SPAWN_TOOL_NAME, catalog(aside=True) if callable(catalog) else None
    )


def _hint_overrides(creature: "Creature") -> dict[str, str] | None:
    """Return the creature's framework-hint overrides, if it declares any."""
    config = getattr(creature.agent, "config", None)
    return getattr(config, "framework_hint_overrides", None) or None


def _build_team_block(engine: "Terrarium", creature: "Creature", graph: Any) -> str:
    """Render what the creature may change; empty for one alone in its graph."""
    elsewhere = kin_elsewhere(engine, creature.creature_id)
    if len(graph.creature_ids) < 2 and not elsewhere:
        return ""
    template = get_framework_hint(HINT_GROUP_GROWTH, _hint_overrides(creature))
    if not is_default_hint(HINT_GROUP_GROWTH, template):
        return (template or "").strip()
    creator = engine._creatures.get(creature.parent_creature_id or "")
    return team_block(
        privileged=creature.is_privileged,
        may_spawn=spawn_limit(creature) != 0,
        limit=spawn_limit(creature),
        child_limit=child_limit(creature),
        creator=creator.name if creator else elsewhere.get("creator") or None,
        has_team=bool(children_of(graph, creature.creature_id))
        or elsewhere.get("has_team", False),
        limits=engine.money.limits_over(creature),
    )


def apply_managed_section(agent: Any, content: str) -> None:
    """Put ``content`` into the agent's system prompt, in the place of any
    prior runtime-graph block."""
    agent.set_system_prompt_section(_OWNER, _marked(content))


def _marked(content: str) -> str:
    return f"{_BEGIN}\n{content}\n{_END}" if content else ""


def strip_group_section(text: str) -> str:
    """``text`` without the section on the group of a creature."""
    start = text.find(_BEGIN)
    if start < 0:
        return text
    end = text.find(_END, start)
    if end < 0:
        return text
    end += len(_END)
    head = text[:start]
    tail = text[end:]
    return head.rstrip() + ("\n" if tail.lstrip() else "") + tail.lstrip()
