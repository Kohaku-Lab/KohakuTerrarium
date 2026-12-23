"""New creatures of a graph on several machines: the rules, the places, the start."""

import asyncio
import time
import uuid
from collections.abc import Iterable, Mapping
from contextlib import suppress
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.channel import generate_message_id
from kohakuterrarium.errors import ConflictError, InvalidRequestError, KTError
from kohakuterrarium.laboratory._internal.client import (
    RequestFailedError,
    RequestTimeoutError,
    ServiceNotAvailableError,
)
from kohakuterrarium.laboratory.bundle import DeployError, push_bundle
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.graph.identity import (
    GraphIdentityError,
    GraphNameConflictError,
    ensure_graph_name_available,
)
from kohakuterrarium.terrarium.multi_node.group.changes import (
    ClusterChanges,
    MachineLostError,
    lost,
    too_old,
)
from kohakuterrarium.terrarium.multi_node.group.joined import Member
from kohakuterrarium.terrarium.service.dto import CreatureInfo
from kohakuterrarium.terrarium.service.limited import typing_as
from kohakuterrarium.terrarium.service.remote import RemoteEngineError
from kohakuterrarium.terrarium.spawn.budget import (
    Place,
    room_below,
    spawn_limit,
    spawn_refusal,
)
from kohakuterrarium.terrarium.tools.common import missing_channel_error
from kohakuterrarium.terrarium.tools.context import GroupContext
from kohakuterrarium.terrarium.tools.deliver import SPAWN_KIND
from kohakuterrarium.terrarium.tools.permission import join_refusal

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.group.host import GroupHost

# A place that nobody gives back, its machine being gone, is free after this.
HELD_SECONDS = 300.0
LEARN_SECONDS = 10.0


@dataclass(frozen=True)
class Reserved:
    """The place of a creature that is being started."""

    machine: str
    parent_id: str
    name: str
    at: float = field(default_factory=time.monotonic)


class SpawnRefused(KTError):
    """The creature was not started; the text is for the one that asked."""


class HostSpawns:
    """Counts living and starting creatures of all machines, and starts them there."""

    def __init__(self, group: "GroupHost") -> None:
        self._group = group
        self._places: dict[str, Reserved] = {}

    async def machines(self, principal: str | None) -> list[str]:
        """The connected machines a creature may choose; an account's own only."""
        names = sorted(self._group.service._remotes)
        rights = await self._rights(principal)
        if rights is None or rights.folders is None:
            return names
        return [name for name in names if rights.on(name).open_here.named]

    async def reserve(
        self, machine: str, *, creature_id: str, name: str, channels: list[str]
    ) -> dict[str, Any]:
        """Hold a place for a child: its ``ticket``, or why it is ``refused``."""
        async with self._group.service._cluster_lock():
            _parts, gctx = await self._group._joined(machine, creature_id)
            self._count_starting(gctx)
            refusal = _refusal(gctx, name, channels)
            if refusal:
                return {"refused": refusal}
            ticket = uuid.uuid4().hex
            self._places[ticket] = Reserved(machine, creature_id, name)
            self._count_starting(gctx)
            size = room_below(gctx.engine, gctx.caller).in_words
        return {"ticket": ticket, "team_size": size}

    def release(self, machine: str, ticket: str) -> None:
        """Give a place back: the creature runs or was not started."""
        place = self._places.get(ticket)
        if place is not None and place.machine == machine:
            del self._places[ticket]

    async def spawn(
        self,
        machine: str,
        *,
        creature_id: str,
        to: str,
        order: Mapping[str, Any],
        principal: str | None = None,
    ) -> dict[str, Any]:
        """Start a child of a creature of ``machine`` on the machine ``to``.

        ``order`` was made there by ``terrarium/tools/spawn_elsewhere.py``. The
        answer is what the tool says, or ``refused``.
        """
        channels = list(order["channels"])
        try:
            await self._require_machine(to, principal)
        except SpawnRefused as exc:
            return {"refused": str(exc)}
        held = await self.reserve(
            machine, creature_id=creature_id, name=order["name"], channels=channels
        )
        if "refused" in held:
            return held
        try:
            info = await self._start(machine, creature_id, to, order, principal)
            return await self._welcome(machine, creature_id, to, info, order)
        except (SpawnRefused, MachineLostError) as exc:
            return {"refused": str(exc)}
        finally:
            self.release(machine, held["ticket"])

    async def _rights(self, principal: str | None) -> CommandAuthority | None:
        """What an account may do; None for a creature that has no limits."""
        if principal is None:
            return None
        known = await self._group.rights(principal)
        return known or CommandAuthority(principal, folders={})

    async def _require_machine(self, to: str, principal: str | None) -> None:
        open_to_it = await self.machines(principal)
        if to in open_to_it:
            return
        away = " It is away." if to in self._group.service._record.left else ""
        there = ", ".join(open_to_it) or "none"
        raise SpawnRefused(
            f"{to!r} is not a connected machine you can use.{away} Machines: {there}."
        )

    async def _start(
        self,
        machine: str,
        creature_id: str,
        to: str,
        order: Mapping[str, Any],
        principal: str | None,
    ) -> CreatureInfo:
        """Send the config over and have the machine start the creature."""
        service = self._group.service
        parts, gctx = await self._group._joined(machine, creature_id)
        rights = await self._rights(principal)
        limited = rights is not None and rights.folders is not None
        pwd = order.get("pwd") or None
        if limited and pwd is None:
            pwd = rights.on(to).open_here.named[0]
        config, deployed = await self._config_there(to, order["config"])
        try:
            body = {
                "config": config,
                "deployed": deployed,
                "own_model": order["own_model"],
                "llm": order["llm"],
                "fallback_llm": order["fallback_llm"],
                "name": order["name"],
                "pwd": pwd,
                "plugins": order["plugins"],
                "graph_id": _id_beside(part["graph_id"] for part in parts),
                "parent_creature_id": creature_id,
                "creator": Place.of(gctx.caller).to_dict(),
                "spawn_limit": order["spawn_limit"],
            }
            with typing_as(rights or CommandAuthority()):
                info = await service.service_for(to).spawn_creature(body)
        except RemoteEngineError as exc:
            text = too_old(to) if exc.kind == "unknown_type" else _failed(to, exc)
            raise SpawnRefused(text) from exc
        except ServiceNotAvailableError as exc:
            raise SpawnRefused(too_old(to)) from exc
        except (
            RequestFailedError,
            ConflictError,
            InvalidRequestError,
            KeyError,
        ) as exc:
            raise SpawnRefused(_failed(to, exc)) from exc
        except RequestTimeoutError as exc:
            raise MachineLostError(lost(to)) from exc
        service.take_in(info, to)
        return info

    async def _config_there(
        self, to: str, config: Mapping[str, Any]
    ) -> tuple[str, str | None]:
        """How the machine names the config, and the folder that was sent for it."""
        if "ref" in config:
            return config["ref"], None
        try:
            root = await push_bundle(
                self._group.service.host, to, config["folder"], config["files"]
            )
        except (DeployError, RequestTimeoutError) as exc:
            raise SpawnRefused(_failed(to, exc)) from exc
        return "/".join(filter(None, (root, config["path"]))), root

    async def _welcome(
        self,
        machine: str,
        creature_id: str,
        to: str,
        info: CreatureInfo,
        order: Mapping[str, Any],
    ) -> dict[str, Any]:
        """Join the new creature to its team, wire it, and give it its task."""
        service = self._group.service
        await service.list_creatures()
        await self._group.kin.settled()
        async with service._cluster_lock():
            parts, gctx = await self._group._joined(machine, creature_id)
            changes = ClusterChanges(self._group, parts, gctx)
            for channel in order["channels"]:
                for direction in ("send", "listen"):
                    try:
                        await changes.wire(
                            gctx.caller.graph_id,
                            info.creature_id,
                            channel,
                            direction,
                            caller_id=creature_id,
                        )
                    except (KTError, KeyError) as exc:
                        raise SpawnRefused(
                            f"spawned {info.name!r} ({info.creature_id}) on {to!r} but "
                            f"could not wire it to {channel!r}; no task was delivered: "
                            f"{exc}"
                        ) from exc
        with suppress(TimeoutError):
            await asyncio.wait_for(self._group.learn(to), LEARN_SECONDS)
        delivered = bool(order["task"]) and await self._give_task(gctx, to, info, order)
        child = gctx.engine._creatures.get(info.creature_id)
        room = room_below(gctx.engine, gctx.caller)
        limit = spawn_limit(child) if child is not None else 0
        return {
            "creature_id": info.creature_id,
            "name": info.name,
            "machine": to,
            "parent_creature_id": creature_id,
            "spawn_limit": "unlimited" if limit is None else limit,
            "team_size": room.in_words,
            "task_delivered": delivered,
            "channels": list(order["channels"]),
        }

    async def _give_task(
        self, gctx: GroupContext, to: str, info: CreatureInfo, order: Mapping[str, Any]
    ) -> bool:
        args = {
            "creature_id": info.creature_id,
            "sender": gctx.caller.name,
            "from_guest": gctx.caller.is_guest,
            "message": order["task"],
            "message_id": generate_message_id(),
            "kind": SPAWN_KIND,
        }
        return "to" in await self._group.deliver(to, info.creature_id, args)

    def _count_starting(self, gctx: GroupContext) -> None:
        """Add the creatures that are being started to a graph, as if they lived."""
        now = time.monotonic()
        self._places = {
            ticket: place
            for ticket, place in self._places.items()
            if now - place.at < HELD_SECONDS
        }
        graph, creatures = gctx.graph, gctx.engine._creatures
        for ticket, place in self._places.items():
            parent = creatures.get(place.parent_id)
            arrived = any(
                one.name == place.name and one.parent_creature_id == place.parent_id
                for one in creatures.values()
            )
            if parent is None or arrived:
                continue
            graph.creature_ids = {*graph.creature_ids, ticket}
            graph.parent_links[ticket] = place.parent_id
            creatures[ticket] = Member(
                creature_id=ticket,
                name=place.name,
                machine=place.machine,
                graph_id=parent.graph_id,
                parent_creature_id=place.parent_id,
            )


def _refusal(gctx: GroupContext, name: str, channels: Iterable[str]) -> str:
    """Why the caller may not have a child of this name on these channels now."""
    refusal = spawn_refusal(gctx.engine, gctx.caller)
    for channel in channels:
        if refusal:
            break
        if channel not in gctx.graph.channels:
            return missing_channel_error(gctx.graph, channel).error
        refusal = join_refusal(gctx, (), channel)
    if refusal:
        return refusal
    try:
        ensure_graph_name_available(
            gctx.engine._topology,
            gctx.engine._creatures,
            graph_id=gctx.graph.graph_id,
            name=name,
        )
    except (GraphIdentityError, GraphNameConflictError) as exc:
        return str(exc)
    return ""


def _id_beside(graph_ids: Iterable[str]) -> str:
    """A graph id that sorts after the first of these, so the team keeps its id."""
    return f"{min(graph_ids)}_{uuid.uuid4().hex[:6]}"


def _failed(to: str, exc: BaseException) -> str:
    reason = exc.args[0] if isinstance(exc, KeyError) and exc.args else exc
    return f"failed to spawn the creature on machine {to!r}: {reason}"


__all__ = ["HostSpawns", "SpawnRefused"]
