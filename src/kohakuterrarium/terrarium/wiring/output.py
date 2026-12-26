"""Terrarium-side resolver for the output-wiring framework feature.

The core layer defines the protocol and a no-op default. This module
provides the real resolver that knows how to look up targets by name
inside a running terrarium and push ``creature_output`` events straight
into their event queues.

Resolution rules:

- ``entry.to == "root"`` (magic string, see ``core.output_wiring.ROOT_TARGET``)
  resolves to the terrarium's root agent. Unknown when no root is
  configured → logged and skipped.
- Any other value is looked up as a creature name in the terrarium.
  Unknown / stopped creatures are logged and skipped.

Delivery only queues: each target has the event on its inbox when ``emit``
returns (``Agent.post_event``), and the source's ``_finalize_processing``
never waits for a turn of the target.
"""

import asyncio
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.events import EventNotice, create_creature_output_event
from kohakuterrarium.core.output_wiring import (
    CIRCLE_NOTE,
    CIRCLE_ROUNDS,
    NOTHING_SAID,
    ROOT_TARGET,
    OutputWiringEntry,
    render_prompt,
)
from kohakuterrarium.terrarium.graph.identity import (
    GraphIdentityError,
    resolve_local_graph_target,
)
from kohakuterrarium.terrarium.graph.ownership import kin_elsewhere
from kohakuterrarium.terrarium.spawn.answer import (
    UNANSWERED,
    UNANSWERED_SILENT,
    is_told_now,
    settled,
)
from kohakuterrarium.terrarium.spawn.cut_off import leave_word
from kohakuterrarium.terrarium.spawn.elsewhere import ask_again
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.core.agent import Agent
    from kohakuterrarium.terrarium.creature.host import Creature

logger = get_logger(__name__)


class TerrariumOutputWiringResolver:
    """Looks up targets inside a terrarium and dispatches events to them.

    Built once by the terrarium runtime (after all creatures and the
    optional root are constructed) and attached to every agent's
    ``_wiring_resolver`` field. Lives for the lifetime of the runtime.
    """

    def __init__(
        self,
        creatures: dict[str, "Creature"],
        root_agent: "Agent | None" = None,
        *,
        engine: Any | None = None,
    ) -> None:
        self._creatures = creatures
        self._root_agent = root_agent
        # Standalone resolvers may omit the engine; when present, its adapter
        # provides remote dispatch after local target resolution fails.
        self._engine = engine
        # Remember which unknown targets we've already warned about so
        # a mis-typed target doesn't spam the log every turn.
        self._warned_missing: set[str] = set()

    def _resolve_target(self, target: str, source: str | None = None) -> "Agent | None":
        """Map a wiring target string to an Agent, or None if unknown.

        On a local miss, consult the engine-level cross-node forwarder
        (``_output_wire_adapter.peer_for_target``) BEFORE warning. If a
        peer is found, the emission will be delivered cross-node by the
        caller (``emit``); log at DEBUG and skip the misleading WARN.
        The WARN only fires when BOTH the local lookup AND the cross-
        node peer lookup miss (i.e. the target truly does not exist
        anywhere in the cluster).
        """
        if target == ROOT_TARGET:
            root_agent = self._resolve_graph_root_agent(source)
            if root_agent is None and not self._has_cross_node_peer(target, source):
                self._warn_once(target, "terrarium has no root agent configured")
            return root_agent

        handle = self._resolve_handle(target, source=source)
        if handle is None:
            if not self._has_cross_node_peer(target, source):
                self._warn_once(target, "no such creature in the source graph")
            return None
        return handle.agent

    def reaches(self, target: str, source: str, *, elsewhere: bool = True) -> bool:
        """Whether a wire of ``source`` to ``target`` ends at a creature now.

        With ``elsewhere``, one that may be on another machine counts too.
        """
        if target == ROOT_TARGET:
            found = self._resolve_graph_root_agent(source)
        else:
            found = self._resolve_handle(target, source=source)
        if found is not None or not elsewhere:
            return found is not None
        return self._has_cross_node_peer(target, source)

    def _has_cross_node_peer(self, target: str, source: str | None) -> bool:
        """Return True iff a cross-node forwarder claims this target.

        When True, also emit a DEBUG log noting the forward. Used by
        ``_resolve_target`` to gate the "unresolved" WARN so it doesn't
        fire for cross-node emissions that are actually delivered via
        ``_output_wire_adapter.forward_event``.
        """
        forwarder = getattr(self._engine, "_output_wire_adapter", None)
        if forwarder is None:
            return False
        try:
            graph_id = self._engine._topology.creature_to_graph.get(source)
            peer = forwarder.peer_for_target(target, graph_id=graph_id)
        except Exception:
            return False
        if peer is None:
            return False
        logger.debug(
            "output_wiring target forwarded cross-node",
            target=target,
            peer=peer,
        )
        return True

    def _resolve_handle(self, target: str, *, source: str = ""):
        if self._engine is None:
            handle = self._creatures.get(target)
            if handle is not None:
                return handle
            matches = [
                creature
                for creature in self._creatures.values()
                if target
                in {
                    getattr(creature, "name", None),
                    getattr(getattr(creature, "config", None), "name", None),
                    getattr(
                        getattr(getattr(creature, "agent", None), "config", None),
                        "name",
                        None,
                    ),
                }
            ]
            return matches[0] if len(matches) == 1 else None
        try:
            resolved = resolve_local_graph_target(
                self._engine._topology,
                self._creatures,
                caller_id=source,
                target=target,
            )
        except GraphIdentityError:
            return None
        return self._creatures.get(resolved.target_id)

    def _resolve_graph_root_agent(self, source: str | None) -> "Agent | None":
        source_handle = self._creatures.get(source or "")
        if self._engine is not None:
            if (
                source_handle is None
                or source_handle.creature_id != source
                or (
                    source_graph := self._engine._topology.creature_to_graph.get(source)
                )
                is None
            ):
                return None
            graph = self._engine._topology.graphs.get(source_graph)
            if graph is None or source not in graph.creature_ids:
                return None
            candidate_ids = graph.creature_ids
        else:
            if source_handle is None:
                source_handle = self._resolve_handle(source or "", source=source or "")
            source_graph = getattr(source_handle, "graph_id", None)
            candidate_ids = self._creatures
        candidates = [
            c
            for creature_id in candidate_ids
            if (c := self._creatures.get(creature_id)) is not None
            if c.creature_id == creature_id
            if getattr(c, "is_privileged", False)
            and (
                self._engine is not None
                or source_graph is None
                or getattr(c, "graph_id", None) == source_graph
            )
        ]
        if not candidates and self._root_agent is not None:
            return self._root_agent
        if not candidates:
            return None
        for creature in candidates:
            if getattr(creature, "creature_id", "") == ROOT_TARGET:
                return creature.agent
        for creature in candidates:
            if getattr(creature, "name", "") == ROOT_TARGET:
                return creature.agent
        return sorted(candidates, key=lambda c: getattr(c, "creature_id", ""))[0].agent

    def _target_identity(self, target: str, target_agent: "Agent") -> str:
        if target == ROOT_TARGET:
            return getattr(
                target_agent,
                "_creature_id",
                getattr(target_agent.config, "name", ROOT_TARGET),
            )
        return getattr(target_agent, "_creature_id", target)

    def _warn_once(self, target: str, reason: str) -> None:
        if target in self._warned_missing:
            return
        self._warned_missing.add(target)
        logger.warning(
            "output_wiring target unresolved - emissions will be dropped",
            target=target,
            reason=reason,
        )

    def waiting_of(self, creature_id: str) -> list[dict[str, Any]]:
        """The outputs of a creature that wait to reach another machine."""
        forwarder = getattr(self._engine, "_output_wire_adapter", None)
        return forwarder.waiting_of(creature_id) if forwarder is not None else []

    async def emit(
        self,
        *,
        source: str,
        content: str,
        source_event_type: str,
        turn_index: int,
        entries: list[OutputWiringEntry],
        note: str = "",
        failed: list[str] | None = None,
        passed: dict[str, int] | None = None,
        ends: bool = False,
    ) -> None:
        """Dispatch one event per entry into the resolved target's queue.

        The receiver reads the name of ``source``; the event has its id.

        ``failed`` names the creatures whose turns failed on the way to this one, and
        ``passed`` how often each creature has passed something on along that way.
        With ``ends`` none of these is woken again.

        A local target has the event when this returns; a remote one gets it
        from a task of its own. No turn of a target is awaited.
        """
        sender = self._creatures.get(source)
        shown = str(getattr(sender, "name", "") or source)
        unfinished = note
        rounds = (passed or {}).get(source, 0)
        for entry in entries:
            silent = entry.with_content and not content.strip()
            note = unfinished or (NOTHING_SAID if silent else "")
            target_agent = self._resolve_target(entry.to, source=source)
            to = entry.to
            if target_agent is not None:
                to = self._target_identity(to, target_agent)
            if to in (passed or ()):
                if ends:
                    continue
                if rounds >= CIRCLE_ROUNDS:
                    note = f"{note} {CIRCLE_NOTE.format(round=rounds)}".strip()
            if target_agent is None:
                # Cross-node fallback: a remote forwarder may know
                # which peer hosts this name.  Only fires when an
                # engine-level adapter is installed (lab-host / lab-
                # client mode); standalone runs miss and skip as before.
                forwarder = getattr(self._engine, "_output_wire_adapter", None)
                if forwarder is not None:
                    source_graph_id = self._engine._topology.creature_to_graph.get(
                        source
                    )
                    peer = forwarder.peer_for_target(entry.to, graph_id=source_graph_id)
                    if peer is not None and source_graph_id is not None:
                        delivered_content = content if entry.with_content else ""
                        prompt_text = render_prompt(
                            entry,
                            source=shown,
                            target=entry.to,
                            content=delivered_content,
                            turn_index=turn_index,
                            source_event_type=source_event_type,
                            note=note,
                        )
                        task = asyncio.create_task(
                            forwarder.forward_event(
                                target_name=entry.to,
                                event={
                                    "type": "creature_output",
                                    "content": delivered_content,
                                    "context": {
                                        "source": source,
                                        "source_name": shown,
                                        "target": entry.to,
                                        "with_content": bool(entry.with_content),
                                        "source_event_type": source_event_type,
                                        "turn_index": turn_index,
                                        **({"note": note} if note else {}),
                                        **({"failed": failed} if failed else {}),
                                        **({"passed": passed} if passed else {}),
                                    },
                                    "prompt_override": prompt_text,
                                },
                                source_creature_id=source,
                                source_graph_id=source_graph_id,
                            ),
                            name=f"wiring_remote_{source}_to_{entry.to}_{turn_index}",
                        )
                        task.add_done_callback(
                            lambda t, tgt=entry.to: _log_task_error(t, source, tgt)
                        )
                        continue
                continue
            target_identity = self._target_identity(entry.to, target_agent)
            if source == target_identity and not entry.allow_self_trigger:
                logger.warning(
                    "output_wiring self-trigger blocked",
                    source=source,
                    target=entry.to,
                    reason="set allow_self_trigger=true on this output_wiring entry to permit it",
                )
                continue
            if not getattr(target_agent, "_running", False):
                logger.debug(
                    "output_wiring target not running - dropping",
                    source=source,
                    target=entry.to,
                )
                continue

            delivered_content = content if entry.with_content else ""
            prompt_text = render_prompt(
                entry,
                source=shown,
                target=entry.to,
                content=delivered_content,
                turn_index=turn_index,
                source_event_type=source_event_type,
                note=note,
            )
            event = create_creature_output_event(
                source=source,
                target=entry.to,
                content=delivered_content,
                with_content=entry.with_content,
                source_event_type=source_event_type,
                turn_index=turn_index,
                prompt_override=prompt_text,
                note=note,
                failed=failed,
                passed=passed,
            )
            event.context["source_name"] = shown
            event.notice = inbound_notice(
                source=shown,
                to=entry.to,
                content=delivered_content,
                with_content=entry.with_content,
                source_event_type=source_event_type,
                turn_index=turn_index,
                note=note,
            )
            target_agent.post_event(event)
            logger.debug(
                "output_wiring emission dispatched",
                source=source,
                target=entry.to,
                with_content=entry.with_content,
                turn_index=turn_index,
            )

    async def tell_creator(
        self,
        *,
        source: str,
        content: str,
        source_event_type: str,
        turn_index: int,
        problem: str = "",
        failed: list[str] | None = None,
        worked: bool = True,
    ) -> None:
        """Tell the creator of ``source`` of a turn it would otherwise not learn of.

        That is a first task that ended without an answer, and a turn that did not
        finish, once until another one does. ``worked``: it called tools.
        """
        creature = self._creatures.get(source)
        if self._engine is None or not getattr(creature, "parent_creature_id", None):
            return
        turn = {
            "content": content,
            "source_event_type": source_event_type,
            "turn_index": turn_index,
        }
        if await is_told_now(self._engine, creature, turn, problem, worked):
            await self._tell(creature, **turn, problem=problem, failed=failed)

    async def rests(self) -> None:
        """A creature is at rest: tell the creators of those that waited for its word,
        and let the drives go on that waited for its work."""
        if self._engine is None:
            return
        async for creature, turn in settled(self._engine):
            await self._tell(creature, **turn)
        ask_again(self._engine, self.rests)
        drives = getattr(self._engine, "_drive_runtime", None)
        if drives is not None:
            drives.on_rest()

    async def take_up(self, graph_id: str, by_itself: bool) -> None:
        """Look after those of a resumed graph that waited for a word when KT stopped.

        Unless KT goes on ``by_itself``, a creator reads of them with its next turn.
        """
        engine = self._engine
        if engine is None:
            return
        for creature in list(engine._creatures.values()):
            if creature.graph_id == graph_id and hasattr(creature, "duty"):
                creature.duty.wake(by_itself)
        if not by_itself:
            async for creature, turn in settled(engine, graph_id):
                if not self._is_wired_to_creator(creature):
                    note = _unanswered(turn["content"])
                    entry = OutputWiringEntry(to=creature.parent_creature_id)
                    shown = {**turn, "source": creature.name, "target": entry.to}
                    leave_word(
                        engine, creature, render_prompt(entry, **shown, note=note)
                    )
        await self.rests()

    def _is_wired_to_creator(self, creature: "Creature") -> bool:
        wires = getattr(creature.agent.config, "output_wiring", None) or ()
        return any(self._is_creator(entry.to, creature) for entry in wires)

    async def _tell(
        self,
        creature: "Creature",
        *,
        content: str,
        source_event_type: str,
        turn_index: int,
        problem: str = "",
        failed: list[str] | None = None,
    ) -> None:
        if self._is_wired_to_creator(creature):
            return
        await self.emit(
            source=creature.creature_id,
            content=content,
            source_event_type=source_event_type,
            turn_index=turn_index,
            entries=[OutputWiringEntry(to=creature.parent_creature_id)],
            note=problem or _unanswered(content),
            failed=failed,
        )

    def _is_creator(self, target: str, creature: "Creature") -> bool:
        """Whether a wire of ``creature`` to ``target`` ends at its creator."""
        creator = creature.parent_creature_id
        there = kin_elsewhere(self._engine, creature.creature_id).get("creator")
        if target in (creator, there):
            return True
        found = self._resolve_handle(target, source=creature.creature_id)
        return found is not None and found.creature_id == creator


def _unanswered(content: str) -> str:
    return UNANSWERED if content.strip() else UNANSWERED_SILENT


def inbound_notice(
    *,
    source: str,
    to: str,
    content: str,
    with_content: bool,
    source_event_type: str,
    turn_index: int,
    note: str = "",
    cross_node: bool = False,
) -> EventNotice:
    """Build the ``wire_inbound`` notice of a delivery from another creature.

    The receiver's chat shows it as "Inbound from <source>" where a turn takes
    the event. Output wiring and every direct message of the group tools use it.
    """
    preview = (content or "").strip()
    if len(preview) > 240:
        preview = preview[:239] + "…"
    preview = "\n".join(part for part in (preview, note) if part)
    return EventNotice(
        "wire_inbound",
        f"Inbound from {source}",
        {
            "from": source,
            "to": to,
            "with_content": with_content,
            "content_preview": preview,
            "source_event_type": source_event_type,
            # The SOURCE's turn number. Never emitted as ``turn_index``:
            # stream frames and store rows interpret that key as
            # receiver-timeline coordinates, and the frontend's branch
            # gate drops frames whose turn/branch pair mixes timelines.
            "source_turn_index": turn_index,
            **({"cross_node": True} if cross_node else {}),
        },
    )


def _log_task_error(task: asyncio.Task, source: str, target: str) -> None:
    """Callback attached to dispatch tasks. Logs any uncaught error."""
    if task.cancelled():
        return
    exc = task.exception()
    if exc is None:
        return
    logger.warning(
        "output_wiring dispatch task errored",
        source=source,
        target=target,
        error=str(exc),
    )
