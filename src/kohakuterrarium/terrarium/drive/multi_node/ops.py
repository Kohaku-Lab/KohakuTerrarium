"""Route Drive operations across multi-node Terrarium workers.

The host owns no agents or drive repositories. Reads target a graph home or fan
out across workers, while per-drive mutations route only to a uniquely verified
canonical home. Assignment across worker boundaries is refused because assignee
execution and repository writes must share one writer. Runtime status and
registration views aggregate worker state without inventing a cluster-wide
revision. The host service supplies remote access, graph-home resolution, and
the drive route cache.
"""

from collections.abc import Collection
from dataclasses import replace
from typing import Any

from kohakuterrarium.terrarium.drive.errors import (
    CrossNodeDriveNotSupportedError,
    DriveNotFoundError,
)
from kohakuterrarium.terrarium.drive.models import (
    ActorRef,
    DriveDelivery,
    DriveProgress,
    DriveStatus,
)
from kohakuterrarium.terrarium.drive.multi_node.homes import (
    ROUTE_ACTOR,
    DriveHomeUnavailableError,
    fanout_list_views,
    read_at_home,
    resolve_delivery_home,
    resolve_drive_home,
    resolve_proposal_home,
    route_drive_write,
)
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest, DrivePatch
from kohakuterrarium.terrarium.drive.service.wire import (
    DriveRuntimeStatus,
    DriveView,
)
from kohakuterrarium.terrarium.multi_node.asking import ask_each
from kohakuterrarium.terrarium.multi_node.channels import (
    cluster_members_for,
    part_there,
)


async def _graph_for(
    service: Any, graph_id: str, creature_ids: Collection[str | None]
) -> str:
    """The part of a session that keeps a Drive for these creatures.

    That is the graph of the first one who is in the session, else ``graph_id`` or
    what runs of its team.
    """
    team = {member for _node, member in cluster_members_for(service, graph_id)}
    for creature_id in filter(None, creature_ids) if len(team) > 1 else ():
        if (graph := await service._creature_graph_id(creature_id)) in team:
            return graph
    return part_there(service, graph_id)


class MultiNodeDriveServiceMixin:
    """Route drive reads and mutations to authoritative worker services."""

    async def get_drive(
        self, drive_id: str, *, actor: ActorRef, is_privileged: bool = False
    ) -> DriveView | None:
        try:
            node_id = await resolve_drive_home(
                self, drive_id, actor=actor, use_cache=False
            )
        except DriveNotFoundError:
            return None
        return await self.service_for(node_id).get_drive(
            drive_id, actor=actor, is_privileged=is_privileged
        )

    async def list_drives(
        self,
        *,
        actor: ActorRef,
        graph_id: str | None = None,
        statuses: "frozenset[DriveStatus] | None" = None,
        kinds: frozenset[str] | None = None,
        assignee_creature_id: str | None = None,
        owner: ActorRef | None = None,
        include_terminal: bool = True,
        is_privileged: bool = False,
    ) -> tuple[DriveView, ...]:
        def call(svc: Any) -> Any:
            return svc.list_drives(
                actor=actor,
                graph_id=graph_id,
                statuses=statuses,
                kinds=kinds,
                assignee_creature_id=assignee_creature_id,
                owner=owner,
                include_terminal=include_terminal,
                is_privileged=is_privileged,
            )

        if graph_id is not None:
            if members := cluster_members_for(self, graph_id):
                views = []
                seen: set[str] = set()
                for node_id, member_graph_id in members:
                    rows = await self.service_for(node_id).list_drives(
                        actor=actor,
                        graph_id=member_graph_id,
                        statuses=statuses,
                        kinds=kinds,
                        assignee_creature_id=assignee_creature_id,
                        owner=owner,
                        include_terminal=include_terminal,
                        is_privileged=is_privileged,
                    )
                    for view in rows:
                        if view.record.drive_id not in seen:
                            seen.add(view.record.drive_id)
                            views.append(view)
                return tuple(views)
            try:
                node_id = await self._resolve_graph_home(graph_id)
            except KeyError:
                return ()
            return await self.service_for(node_id).list_drives(
                actor=actor,
                graph_id=graph_id,
                statuses=statuses,
                kinds=kinds,
                assignee_creature_id=assignee_creature_id,
                owner=owner,
                include_terminal=include_terminal,
                is_privileged=is_privileged,
            )
        return await fanout_list_views(self, call)

    async def assert_drive_in_graph(
        self,
        drive_id: str,
        graph_id: str,
        *,
        actor: ActorRef,
        is_privileged: bool = False,
    ) -> None:
        """Raise unless one part of the session, whichever has it, holds the Drive."""
        members = cluster_members_for(self, graph_id)
        missing = DriveNotFoundError(f"no Drive {drive_id!r} in graph {graph_id!r}")
        if not members:
            try:
                members = [(await self._resolve_graph_home(graph_id), graph_id)]
            except KeyError as exc:
                raise missing from exc
        for node_id, member in members:
            try:
                await self.service_for(node_id).assert_drive_in_graph(
                    drive_id, member, actor=actor, is_privileged=is_privileged
                )
                return
            except DriveNotFoundError as exc:
                missing = exc
        raise missing

    async def list_drive_progress(
        self,
        drive_id: str,
        *,
        actor: ActorRef | None = None,
        is_privileged: bool = False,
    ) -> tuple[DriveProgress, ...]:
        return await read_at_home(
            self,
            drive_id,
            lambda home: home.list_drive_progress(
                drive_id, actor=actor, is_privileged=is_privileged
            ),
            actor=actor or ROUTE_ACTOR,
        )

    async def list_drive_deliveries(
        self,
        drive_id: str,
        *,
        actor: ActorRef | None = None,
        is_privileged: bool = False,
    ) -> tuple[DriveDelivery, ...]:
        return await read_at_home(
            self,
            drive_id,
            lambda home: home.list_drive_deliveries(
                drive_id, actor=actor, is_privileged=is_privileged
            ),
            actor=actor or ROUTE_ACTOR,
        )

    async def list_drive_audit(
        self,
        drive_id: str,
        *,
        actor: ActorRef | None = None,
        is_privileged: bool = False,
    ) -> tuple[Any, ...]:
        return await read_at_home(
            self,
            drive_id,
            lambda home: home.list_drive_audit(
                drive_id, actor=actor, is_privileged=is_privileged
            ),
            actor=actor or ROUTE_ACTOR,
        )

    async def drive_runtime_status(self) -> DriveRuntimeStatus:
        """Aggregate available worker runtime status without a global revision."""
        enabled = False
        durability: str | None = None
        counts: dict[str, int] = {}
        registrations: list[dict[str, Any]] = []
        seen_regs: set[str] = set()
        for _node_id, status in await ask_each(
            (node_id, svc.drive_runtime_status())
            for node_id, svc in self._remotes.items()
        ):
            if isinstance(status, BaseException):
                continue
            enabled = enabled or status.enabled
            durability = durability or status.durability
            for key, value in status.counts.items():
                counts[key] = counts.get(key, 0) + value
            for reg in status.registrations:
                name = reg.get("name")
                if name not in seen_regs:
                    seen_regs.add(name)
                    registrations.append(dict(reg))
        # Workers may run different registry configurations, so no cluster-wide
        # running revision is meaningful.
        return DriveRuntimeStatus(
            enabled=enabled,
            durability=durability,
            registrations=tuple(registrations),
            counts=counts,
            running_revision=None,
        )

    async def list_drive_registrations(self) -> tuple[dict[str, Any], ...]:
        merged: list[dict[str, Any]] = []
        seen: set[str] = set()
        for _node_id, regs in await ask_each(
            (node_id, svc.list_drive_registrations())
            for node_id, svc in self._remotes.items()
        ):
            if isinstance(regs, BaseException):
                continue
            for reg in regs:
                name = reg.get("name")
                if name not in seen:
                    seen.add(name)
                    merged.append(dict(reg))
        return tuple(merged)

    async def create_drive(
        self,
        request: CreateDriveRequest,
        *,
        graph_id: str,
        actor: ActorRef,
        is_privileged: bool = False,
        operator: bool = False,
    ) -> DriveView:
        owner = request.scope_id if request.scope_type == "creature" else None
        part = await _graph_for(self, graph_id, [owner, request.assignee_creature_id])
        if request.scope_type == "graph" and request.scope_id == graph_id:
            request = replace(request, scope_id=part)
        node_id = await self._resolve_graph_home(part)
        return await self.service_for(node_id).create_drive(
            request,
            graph_id=part,
            actor=actor,
            is_privileged=is_privileged,
            operator=operator,
        )

    async def update_drive(
        self,
        drive_id: str,
        patch: DrivePatch,
        *,
        expected_revision: int,
        actor: ActorRef,
        idempotency_key: str | None = None,
        is_privileged: bool = False,
    ) -> DriveView:
        return await route_drive_write(
            self,
            drive_id,
            lambda svc: svc.update_drive(
                drive_id,
                patch,
                expected_revision=expected_revision,
                actor=actor,
                idempotency_key=idempotency_key,
                is_privileged=is_privileged,
            ),
            actor=actor,
        )

    async def assign_drive(
        self,
        drive_id: str,
        assignee_creature_id: str,
        assignee_graph_id: str,
        *,
        expected_revision: int,
        actor: ActorRef,
        idempotency_key: str | None = None,
        is_privileged: bool = False,
        operator: bool = False,
    ) -> DriveView:
        home = await resolve_drive_home(self, drive_id, actor=actor, use_cache=False)
        assignee_graph_id = await _graph_for(
            self, assignee_graph_id, [assignee_creature_id]
        )
        try:
            assignee_home = await self._resolve_graph_home(assignee_graph_id)
        except KeyError:
            # Unknown graph placement is delegated to the authoritative worker
            # instead of being misclassified as a cross-node assignment.
            assignee_home = home
        if assignee_home != home:
            raise CrossNodeDriveNotSupportedError(
                f"Drive {drive_id!r} is homed on {home!r} but assignee graph "
                f"{assignee_graph_id!r} lives on {assignee_home!r}; cross-node Drive "
                "assignment is not supported in v1 (design §10.1)"
            )
        return await self.service_for(home).assign_drive(
            drive_id,
            assignee_creature_id,
            assignee_graph_id,
            expected_revision=expected_revision,
            actor=actor,
            idempotency_key=idempotency_key,
            is_privileged=is_privileged,
            operator=operator,
        )

    async def unassign_drive(
        self,
        drive_id: str,
        *,
        expected_revision: int,
        actor: ActorRef,
        idempotency_key: str | None = None,
        is_privileged: bool = False,
    ) -> DriveView:
        return await route_drive_write(
            self,
            drive_id,
            lambda svc: svc.unassign_drive(
                drive_id,
                expected_revision=expected_revision,
                actor=actor,
                idempotency_key=idempotency_key,
                is_privileged=is_privileged,
            ),
            actor=actor,
        )

    async def transfer_drive_owner(
        self,
        drive_id: str,
        new_owner: ActorRef,
        *,
        expected_revision: int,
        actor: ActorRef,
        idempotency_key: str | None = None,
        is_privileged: bool = False,
    ) -> DriveView:
        return await route_drive_write(
            self,
            drive_id,
            lambda svc: svc.transfer_drive_owner(
                drive_id,
                new_owner,
                expected_revision=expected_revision,
                actor=actor,
                idempotency_key=idempotency_key,
                is_privileged=is_privileged,
            ),
            actor=actor,
        )

    async def transition_drive(
        self,
        drive_id: str,
        target_status: DriveStatus,
        *,
        expected_revision: int,
        actor: ActorRef,
        status_reason: str | None = None,
        idempotency_key: str | None = None,
        is_privileged: bool = False,
    ) -> DriveView:
        return await route_drive_write(
            self,
            drive_id,
            lambda svc: svc.transition_drive(
                drive_id,
                target_status,
                expected_revision=expected_revision,
                actor=actor,
                status_reason=status_reason,
                idempotency_key=idempotency_key,
                is_privileged=is_privileged,
            ),
            actor=actor,
        )

    async def wake_drive(
        self,
        drive_id: str,
        *,
        actor: ActorRef,
        expected_revision: int | None = None,
        is_privileged: bool = False,
    ) -> DriveView:
        return await route_drive_write(
            self,
            drive_id,
            lambda svc: svc.wake_drive(
                drive_id,
                actor=actor,
                expected_revision=expected_revision,
                is_privileged=is_privileged,
            ),
            actor=actor,
        )

    async def report_drive_progress(
        self,
        drive_id: str,
        *,
        summary: str,
        evidence: dict[str, Any] | None,
        actor: ActorRef,
        idempotency_key: str | None = None,
        is_privileged: bool = False,
    ) -> DriveProgress:
        return await route_drive_write(
            self,
            drive_id,
            lambda svc: svc.report_drive_progress(
                drive_id,
                summary=summary,
                evidence=evidence,
                actor=actor,
                idempotency_key=idempotency_key,
                is_privileged=is_privileged,
            ),
            actor=actor,
        )

    async def propose_drive_transition(
        self,
        drive_id: str,
        target_status: DriveStatus,
        *,
        actor: ActorRef,
        evidence: dict[str, Any] | None = None,
        reason: str | None = None,
        expected_revision: int | None = None,
        is_privileged: bool = False,
    ) -> DriveView | dict[str, Any]:
        node_id = await resolve_drive_home(self, drive_id, actor=actor, use_cache=False)
        result = await self.service_for(node_id).propose_drive_transition(
            drive_id,
            target_status,
            actor=actor,
            evidence=evidence,
            reason=reason,
            expected_revision=expected_revision,
            is_privileged=is_privileged,
        )
        # Proposal caching is advisory; approval reprobes all workers because
        # ownership may change before the mutation.
        if isinstance(result, dict) and result.get("proposal_id"):
            self._drive_routes.bind_home(
                "proposal",
                result["proposal_id"],
                node_id,
                generation=getattr(self, "_membership_epoch", 0),
            )
        return result

    async def approve_drive_proposal(
        self,
        proposal_id: str,
        *,
        actor: ActorRef,
        is_privileged: bool = False,
        operator: bool = False,
        drive_id: str | None = None,
        graph_id: str | None = None,
    ) -> DriveView:
        # Read-only uniqueness probes select the worker; that worker still checks
        # drive and graph binding before approval.
        node_id = await resolve_proposal_home(self, proposal_id)
        return await self.service_for(node_id).approve_drive_proposal(
            proposal_id,
            actor=actor,
            is_privileged=is_privileged,
            operator=operator,
            drive_id=drive_id,
            graph_id=graph_id,
        )

    async def retire_drive(
        self,
        drive_id: str,
        *,
        expected_revision: int,
        actor: ActorRef,
        idempotency_key: str | None = None,
        is_privileged: bool = False,
    ) -> DriveView:
        return await route_drive_write(
            self,
            drive_id,
            lambda svc: svc.retire_drive(
                drive_id,
                expected_revision=expected_revision,
                actor=actor,
                idempotency_key=idempotency_key,
                is_privileged=is_privileged,
            ),
            actor=actor,
        )

    async def replay_drive_delivery(
        self,
        delivery_id: str,
        *,
        actor: ActorRef,
        is_privileged: bool = False,
        graph_id: str | None = None,
    ) -> DriveDelivery:
        node_id = await self._resolve_delivery_home(delivery_id)
        return await self.service_for(node_id).replay_drive_delivery(
            delivery_id,
            actor=actor,
            is_privileged=is_privileged,
            graph_id=graph_id,
        )

    async def _resolve_delivery_home(self, delivery_id: str) -> str:
        """Resolve the unique delivery home for administrative replay."""
        return await resolve_delivery_home(self, delivery_id)

    async def reconfigure_drive_runtime(
        self, registrations: Any, *, actor: ActorRef
    ) -> str:
        # Registration instances are process-local objects, so configuration must
        # target each worker's settings surface directly.
        raise CrossNodeDriveNotSupportedError(
            "reconfigure_drive_runtime with registration instances is not routable "
            "cross-node; apply per-node Drive settings via "
            "Studio.nodes[node].settings.drives.apply"
        )


__all__ = ["MultiNodeDriveServiceMixin", "DriveHomeUnavailableError"]
