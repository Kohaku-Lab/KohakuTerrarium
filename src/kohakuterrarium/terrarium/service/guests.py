"""Requests of agents outside KT, carried to the machine their graph lives on."""

from typing import Any, Protocol

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.utils.deferred import deferred

handle = deferred("kohakuterrarium.terrarium.guest.requests:handle")
follow_limits = deferred("kohakuterrarium.terrarium.guest.seat:follow_limits")
record_of = deferred("kohakuterrarium.terrarium.guest.seat:record_of")
seat_of = deferred("kohakuterrarium.terrarium.guest.seat:seat_of")
take_seat = deferred("kohakuterrarium.terrarium.guest.seat:take_seat")


class GuestServiceProtocol(Protocol):
    async def seat_guest(
        self,
        creature_id: str,
        *,
        guest_id: str,
        name: str,
        privileged: bool = False,
        avoid: list[str] | None = None,
    ) -> dict[str, Any]: ...

    async def guest_request(
        self, creature_id: str, *, verb: str, body: dict[str, Any]
    ) -> dict[str, Any]: ...


class LocalGuestServiceMixin:
    async def seat_guest(
        self,
        creature_id: str,
        *,
        guest_id: str,
        name: str,
        privileged: bool = False,
        avoid: list[str] | None = None,
    ) -> dict[str, Any]:
        """Seat a guest in the graph of ``creature_id``, unless it was sent away."""
        if guest_id in self._engine._dismissed_guests:
            return {"dismissed": True}
        graph_id = self._engine.get_creature(creature_id).graph_id
        guest = await take_seat(
            self._engine,
            graph_id,
            guest_id=guest_id,
            name=name,
            privileged=privileged,
            avoid=avoid,
        )
        return {
            "guest_id": guest.creature_id,
            "name": guest.name,
            "graph_id": guest.graph_id,
            "cursor": record_of(guest).end(),
        }

    async def guest_request(
        self, creature_id: str, *, verb: str, body: dict[str, Any]
    ) -> dict[str, Any]:
        """Run one request of the seated guest ``creature_id``."""
        guest = seat_of(self._engine, creature_id)
        if guest is None:
            raise NotFoundError("The guest is not in the session.")
        follow_limits(self._engine, guest)
        return await handle(self._engine, guest, verb, body)


class RemoteGuestServiceMixin:
    """A guest may make creatures, so the limits of its account go along."""

    async def seat_guest(self, creature_id: str, **kwargs) -> dict[str, Any]:
        return await self._making_req(
            "seat_guest", {"creature_id": creature_id, **kwargs}
        )

    async def guest_request(self, creature_id: str, **kwargs) -> dict[str, Any]:
        return await self._making_req(
            "guest_request", {"creature_id": creature_id, **kwargs}
        )


class MultiNodeGuestServiceMixin:
    async def seat_guest(self, creature_id: str, **kwargs) -> dict[str, Any]:
        return await self._route_per_creature(
            creature_id, lambda svc: svc.seat_guest(creature_id, **kwargs)
        )

    async def guest_request(self, creature_id: str, **kwargs) -> dict[str, Any]:
        return await self._route_per_creature(
            creature_id, lambda svc: svc.guest_request(creature_id, **kwargs)
        )
