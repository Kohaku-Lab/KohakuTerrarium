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
from kohakuterrarium.laboratory._internal.protocol import too_old
from kohakuterrarium.laboratory.bundle import DeployError, WireFiles, push_bundle
from kohakuterrarium.terrarium.child_model import spawn_model_refusal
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
)
from kohakuterrarium.terrarium.multi_node.group.joined import Member
from kohakuterrarium.terrarium.multi_node.looks import look_for
from kohakuterrarium.terrarium.multi_node.record import HOST_NODE
from kohakuterrarium.terrarium.service.dto import CreatureInfo
from kohakuterrarium.terrarium.service.limited import typing_as
from kohakuterrarium.terrarium.service.remote import RemoteEngineError
from kohakuterrarium.terrarium.spawn.answer import SPAWN_KIND
from kohakuterrarium.terrarium.spawn.budget import (
    Place,
    room_below,
    spawn_limit,
    spawn_refusal,
)
from kohakuterrarium.terrarium.spawn.planned import grown_past_plan
from kohakuterrarium.terrarium.tools.common import missing_channel_error
from kohakuterrarium.terrarium.tools.context import GroupContext
from kohakuterrarium.terrarium.tools.permission import join_refusal
from kohakuterrarium.utils.deferred import deferred

if TYPE_CHECKING:
    from kohakuterrarium.llm.presets.usable import UsableModel
    from kohakuterrarium.terrarium.multi_node.group.host import GroupHost

models_on = deferred("kohakuterrarium.terrarium.multi_node.group.models:models_on")

# A place that nobody gives back, its machine being gone, is free after this.
HELD_SECONDS = 300.0
LEARN_SECONDS = 10.0


@dataclass(frozen=True)
class Reserved:
    """The place of a creature that is being started."""

    machine: str
    parent_id: str
    name: str
    graph_id: str
    look: str
    at: float = field(default_factory=time.monotonic)


@dataclass
class Order:
    """How far the creature is that a machine asked for."""

    creature_id: str = ""
    called_off: bool = False
    at: float = field(default_factory=time.monotonic)


class SpawnRefused(KTError):
    """The creature was not started; the text is for the one that asked."""


class HostSpawns:
    """Counts living and starting creatures of all machines, and starts them there."""

    def __init__(self, group: "GroupHost") -> None:
        self._group = group
        self._places: dict[str, Reserved] = {}
        # (sender, id of the order) -> how far it is.
        self._orders: dict[tuple[str, str], Order] = {}
        # (sender, receiver, name) of a config folder that was sent -> its path there.
        self._folders: dict[tuple[str, str, str], str] = {}

    async def machines(self) -> list[str]:
        """The workers a creature may choose; those of its account only.

        The host is no choice: a worker does not decide what runs there.
        """
        names = sorted(self._group.service.connected_nodes())
        rights = await self.account_rights()
        if rights.folders is None:
            return names
        return [name for name in names if rights.on(name).open_here.named]

    async def models(self, machine: str) -> "dict[str, list[UsableModel] | str]":
        """What a creature of ``machine`` may name for a child on each other worker, or
        why that is not known."""
        others = [name for name in await self.machines() if name != machine]
        return await models_on(self._group.service, others)

    async def reserve(
        self, machine: str, *, creature_id: str, name: str, channels: list[str]
    ) -> dict[str, Any]:
        """Hold a place and a look for a child: its ``ticket``, or why it is ``refused``."""
        async with self._group.service._cluster_lock():
            parts, gctx = await self._group._joined(machine, creature_id)
            self._count_starting(gctx)
            refusal = _refusal(gctx, name, channels)
            if refusal:
                return {"refused": refusal}
            ticket = uuid.uuid4().hex
            graph_id = parts[0]["graph_id"]
            look = look_for(self._group.service, graph_id)
            held = Reserved(machine, creature_id, name, graph_id, look)
            self._places[ticket] = held
            self._count_starting(gctx)
            size = room_below(gctx.engine, gctx.caller).in_words
            grown = grown_past_plan(gctx.graph)
        return {"ticket": ticket, "team_size": size, "group_size": grown, "look": look}

    def looks_held(self) -> list[tuple[str, str]]:
        """The graph and the look of every creature that is being started."""
        return [(place.graph_id, place.look) for place in self._places.values()]

    def release(self, machine: str, ticket: str) -> None:
        """Give a place back: the creature runs or was not started."""
        place = self._places.get(ticket)
        if place is not None and place.machine == machine:
            del self._places[ticket]

    async def take_files(
        self,
        machine: str,
        *,
        creature_id: str,
        to: str,
        folder: str,
        files: WireFiles,
    ) -> dict[str, Any]:
        """Pass on files of a config folder that a spawn names afterwards.

        What a creature there wrote into the folder stays.
        """
        await self._group._joined(machine, creature_id)
        try:
            await self._require_machine(to)
            root = await push_bundle(
                self._group.service.host, to, folder, files, keep_changed=True
            )
        except SpawnRefused as exc:
            return {"refused": str(exc)}
        except ServiceNotAvailableError:
            return {"refused": too_old(to)}
        except (DeployError, RequestTimeoutError) as exc:
            return {"refused": _failed(to, exc)}
        self._folders[machine, to, folder] = root
        return {}

    async def spawn(
        self,
        machine: str,
        *,
        creature_id: str,
        to: str,
        order: Mapping[str, Any],
        order_id: str = "",
    ) -> dict[str, Any]:
        """Start a child of a creature of ``machine`` on the machine ``to``.

        ``order`` was made there by ``terrarium/tools/spawn/elsewhere.py``. The
        answer is what the tool says, or ``refused``. With an ``order_id`` it can be
        called off.
        """
        channels = list(order["channels"])
        try:
            await self._require_machine(to)
            await self._require_model(to, order["llm"])
        except SpawnRefused as exc:
            return {"refused": str(exc)}
        held = await self.reserve(
            machine, creature_id=creature_id, name=order["name"], channels=channels
        )
        if "refused" in held:
            return held
        ordered = self._begin(machine, order_id)
        try:
            dressed = {**order, "look": held["look"]}
            info = await self._start(machine, creature_id, to, dressed)
            ordered.creature_id = info.creature_id
            if ordered.called_off:
                await self._take_back(ordered)
                raise SpawnRefused(f"the start of {info.name!r} was called off")
            return await self._welcome(machine, creature_id, to, info, order, ordered)
        except (SpawnRefused, MachineLostError) as exc:
            return {"refused": str(exc)}
        finally:
            self.release(machine, held["ticket"])

    async def call_off(self, machine: str, order_id: str) -> None:
        """Remove what an order started, or will: whoever gave it was stopped."""
        ordered = self._orders.get((machine, order_id))
        if ordered is not None and not ordered.called_off:
            ordered.called_off = True
            await self._take_back(ordered)

    def _begin(self, machine: str, order_id: str) -> Order:
        """A new order. It is known for a while after its end, since its answer may
        cross the news that it is called off."""
        now = time.monotonic()
        for key, one in list(self._orders.items()):
            if now - one.at > HELD_SECONDS:
                del self._orders[key]
        ordered = Order()
        if order_id:
            self._orders[machine, order_id] = ordered
        return ordered

    async def _take_back(self, ordered: Order) -> None:
        if ordered.creature_id:
            with suppress(KeyError):
                await self._group.service.remove_creature(
                    ordered.creature_id, subtree=True
                )

    async def account_rights(self) -> CommandAuthority:
        """What the account of this node may do now; all without accounts."""
        renew = self._group.service.messages.renew
        if renew is None:
            return CommandAuthority()
        rights = await asyncio.to_thread(renew, CommandAuthority())
        return rights or CommandAuthority(folders={})

    async def _require_machine(self, to: str) -> None:
        open_to_it = await self.machines()
        if to in open_to_it:
            return
        there = ", ".join(open_to_it) or "none"
        if to == HOST_NODE:
            text = "A creature of another machine cannot start one on the host."
        else:
            away = " It is away." if to in self._group.service._record.left else ""
            text = f"{to!r} is not a connected machine you can use.{away}"
        raise SpawnRefused(f"{text} Machines: {there}.")

    async def _require_model(self, to: str, selector: str | None) -> None:
        """A machine that does not tell its models says itself what is wrong."""
        if not selector:
            return
        usable = (await models_on(self._group.service, [to]))[to]
        if isinstance(usable, str):
            return
        refused = await asyncio.to_thread(
            spawn_model_refusal, selector, usable, machine=to
        )
        if refused:
            raise SpawnRefused(refused)

    async def _start(
        self,
        machine: str,
        creature_id: str,
        to: str,
        order: Mapping[str, Any],
    ) -> CreatureInfo:
        """Send the config over and have the machine start the creature."""
        service = self._group.service
        parts, gctx = await self._group._joined(machine, creature_id)
        rights = await self.account_rights()
        pwd = order.get("pwd") or None
        if rights.folders is not None and pwd is None:
            pwd = rights.on(to).open_here.named[0]
        config, deployed = self._config_there(machine, to, order["config"])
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
                "by_hand": order.get("by_hand") or [],
                "graph_id": _id_beside(part["graph_id"] for part in parts),
                "parent_creature_id": creature_id,
                "creator": Place.of(gctx.caller).to_dict(),
                "spawn_limit": order["spawn_limit"],
                "look": order["look"],
            }
            with typing_as(rights):
                info = await service.service_for(to).spawn_creature(body)
        except RemoteEngineError as exc:
            raise SpawnRefused(_failed(to, exc)) from exc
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

    def _config_there(
        self, machine: str, to: str, config: Mapping[str, Any]
    ) -> tuple[str, str | None]:
        """How the machine names the config, and the folder that was sent for it."""
        if "ref" in config:
            return config["ref"], None
        root = self._folders.get((machine, to, config["folder"]), "")
        if not root:
            raise SpawnRefused(_failed(to, "its config folder did not arrive"))
        return "/".join(filter(None, (root, config["path"]))), root

    async def _welcome(
        self,
        machine: str,
        creature_id: str,
        to: str,
        info: CreatureInfo,
        order: Mapping[str, Any],
        ordered: Order,
    ) -> dict[str, Any]:
        """Join the new creature to its team, wire it, and give it its task."""
        service = self._group.service
        await service.list_creatures(nodes={machine, to})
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
                            task_follows=bool(order["task"]),
                        )
                    except (KTError, KeyError) as exc:
                        raise SpawnRefused(
                            f"spawned {info.name!r} ({info.creature_id}) on {to!r} but "
                            f"could not wire it to {channel!r}; no task was delivered: "
                            f"{exc}"
                        ) from exc
        with suppress(TimeoutError):
            await asyncio.wait_for(self._group.learn(to), LEARN_SECONDS)
        delivered = (
            bool(order["task"])
            and not ordered.called_off
            and await self._give_task(gctx, to, info, order)
        )
        child = gctx.engine._creatures.get(info.creature_id)
        room = room_below(gctx.engine, gctx.caller)
        limit = spawn_limit(child) if child is not None else 0
        return {
            "creature_id": info.creature_id,
            "name": info.name,
            "machine": to,
            "llm": info.llm_name,
            "parent_creature_id": creature_id,
            "spawn_limit": "unlimited" if limit is None else limit,
            "team_size": room.in_words,
            "group_size": grown_past_plan(gctx.graph),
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
