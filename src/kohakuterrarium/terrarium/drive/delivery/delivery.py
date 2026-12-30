"""Drive outbox dispatcher: claim, schedule, admit, settle, retry (design §5).

The dispatcher owns one background task per manager. New work wakes it at once;
otherwise it rests until the next thing falls due (``rest.py``). Before delivery it revalidates revision, epoch, assignment, and
readiness; stale rows are superseded. Registrations may project bounded event
context, but framework identity remains authoritative.

Physical admission is separate from later turn settlement. Stopped assignees are
deferred without failure, transient failures use injected-clock backoff, and
exhausted attempts dead-letter the delivery and normally block its drive.
"""

import asyncio
import json
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any

from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.terrarium.drive.config import DriveRuntimeConfig
from kohakuterrarium.terrarium.drive.delivery.failure import (
    DeliveryFailureMixin,
)
from kohakuterrarium.terrarium.drive.delivery.rest import Rest
from kohakuterrarium.terrarium.drive.models import (
    USER_INTERRUPTED_REASON,
    DriveAssignment,
    DriveDelivery,
    DriveRecord,
)
from kohakuterrarium.terrarium.drive.policy import (
    DeliveryFailureKind,
    DriveScheduleItem,
    is_delivery_stale,
    schedule_sort_key,
)
from kohakuterrarium.terrarium.drive.registration.options import json_bytes
from kohakuterrarium.terrarium.drive.repository.repository import Mutation
from kohakuterrarium.terrarium.drive.sink import (
    DriveDeliverySink,
    DriveObserver,
    Settlement,
    SettlementSource,
    SettlementStatus,
    emit_observation,
)
from kohakuterrarium.terrarium.drive.snapshot.snapshot import EnabledRegistrySnapshot
from kohakuterrarium.terrarium.drive.store.store import DriveRepositoryClosedError
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Delivery reason selects the event type; registrations cannot replace framework
# identity, revision, or lifecycle fields.
DRIVE_READY_EVENT = "drive_ready"
DRIVE_RESUME_EVENT = "drive_resume"
DRIVE_RECOVERY_EVENT = "drive_recovery"
_EVENT_TYPE_BY_REASON = {"resume": DRIVE_RESUME_EVENT, "recovery": DRIVE_RECOVERY_EVENT}

# Every recovery prompt must disclose that the prior attempt may have side effects.
RECOVERY_WARNING = (
    "A previous attempt may have executed side effects. Inspect current state "
    "and reconcile before repeating actions. Use the delivery ID as an "
    "idempotency key where supported."
)

# Dispatcher shutdown releases claims that have not reached physical admission.
_CLAIMED_STATE = "claimed"
# How much of a spec the event of a drive carries.
_SPEC_CHARS = 4000
QUEUED_STATES = frozenset({"pending", "retry_wait", _CLAIMED_STATE})


@dataclass(frozen=True)
class RunningTurn:
    """A delivery its creature works on, and what tells how that ended."""

    delivery: DriveDelivery
    ends: asyncio.Future
    withdrawn: bool = False


class DriveDispatcher(DeliveryFailureMixin):
    """Claim due deliveries, admit them to creatures, and track settlement."""

    def __init__(
        self,
        *,
        repository: Any,
        snapshot_provider: Callable[[], EnabledRegistrySnapshot | None],
        config: DriveRuntimeConfig,
        sink: DriveDeliverySink,
        clock: Callable[[], datetime],
        rng: Any,
        observer: DriveObserver | None = None,
        owner: str = "drive-dispatcher",
        readiness_generation: Callable[[str], int] | None = None,
        awaits_user: Callable[[DriveRecord], bool] | None = None,
        scan_callback: Callable[[], Awaitable[None]] | None = None,
        after_round: Callable[[], Awaitable[None]] | None = None,
        ack_callback: Callable[[str], Awaitable[None]] | None = None,
        interrupt_callback: Callable[[str], Awaitable[None]] | None = None,
        lease_seconds: float = 30.0,
        scan_interval: float = 5.0,
    ) -> None:
        self._repo = repository
        self._snapshot_provider = snapshot_provider
        self._config = config
        self._sink = sink
        self._clock = clock
        self._rng = rng
        self._observer = observer
        self._owner = owner
        self._readiness_gen = readiness_generation or (lambda _drive_id: 0)
        # Whether a drive waits until the user has approved its end.
        self._awaits_user = awaits_user or (lambda _record: False)
        self._scan_callback = scan_callback
        self._after_round = after_round
        self._ack_callback = ack_callback
        self._interrupt_callback = interrupt_callback
        self._lease_seconds = lease_seconds
        self._rest = Rest(
            clock=clock,
            interval=scan_interval,
            takes=getattr(sink, "takes_deliveries", None),
        )
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stop_watching: Callable[[], None] | None = None
        self._task: asyncio.Task | None = None
        self._stopping = False
        self._leaves_turns = False
        # Serial admission per assignee prevents concurrent drive turns from
        # bypassing fairness accounting.
        self._inflight: dict[str, str] = {}
        # Whether creatures get work from here: not while the graph changes.
        self._gives = True
        # Claimed in this round, and not looked at yet.
        self._claimed: set[str] = set()
        self._consecutive: dict[str, int] = {}
        self._settle_tasks: set[asyncio.Task] = set()
        self._settling: dict[str, asyncio.Task] = {}
        self._turns: dict[str, RunningTurn] = {}
        # Clear while it is being written down that a creature has a delivery.
        self._noted = asyncio.Event()
        self._noted.set()
        # Taken back before their turn; whatever still runs for them is ignored.
        self._withdrawn: set[str] = set()

    def notify(self) -> None:
        """Wake the claim loop after new or changed delivery work."""
        self._rest.look_now()

    @property
    def rest(self) -> Rest:
        """Where a round tells when the next one is due."""
        return self._rest

    def _on_change(self) -> None:
        """Look at a write nobody announced; what a round writes itself is known."""
        try:
            here = asyncio.get_running_loop() is self._loop
        except RuntimeError:
            here = False
        if not here:
            try:
                self._loop.call_soon_threadsafe(self._rest.look_soon)
            except RuntimeError:
                # The loop is closed and the dispatcher gone with it.
                pass
        elif asyncio.current_task() is not self._task:
            self._rest.look_soon()

    async def start(self) -> None:
        """Start the dispatcher unless it is already running."""
        if self._task is not None:
            return
        self._stopping = self._leaves_turns = False
        self._loop = asyncio.get_running_loop()
        watch = getattr(self._repo, "watch_changes", None)
        self._stop_watching = watch(self._on_change) if watch is not None else None
        self._task = asyncio.create_task(self._run())

    async def stop(self, *, leave_turns: bool = False) -> None:
        """Stop the loop, drain settlements, and release outstanding claims.

        With ``leave_turns`` nobody waits for a turn that runs: this process ends, and its
        delivery stays admitted for the next one, as after a crash.

        Repository closure may race shutdown. In that case no claim can be
        released through the closed store, so closure is treated as quiescence.
        """
        self._leaves_turns = leave_turns
        task = self._task
        self._task = None
        if self._stop_watching is not None:
            self._stop_watching()
            self._stop_watching = None
        if task is not None:
            self._stopping = True
            self.notify()
            try:
                await task
            except asyncio.CancelledError:  # pragma: no cover
                pass
        await self._drain_settlements()
        try:
            await self._release_claims()
        except DriveRepositoryClosedError:
            pass

    def is_in_flight(self, delivery: DriveDelivery) -> bool:
        """Whether the turn of ``delivery`` is on its way or running here."""
        key = delivery.delivery_id
        return key in self._claimed or key in self._inflight.values()

    async def withdraw(self, drive_id: str) -> None:
        """Take back the deliveries of a drive whose turn has not begun.

        Queued ones need no care: dispatch drops them as stale.
        """
        for delivery in await self._repo.list_deliveries(drive_id):
            if delivery.state not in (_CLAIMED_STATE, "admitted"):
                continue
            assignee, key = delivery.assignee_creature_id, delivery.delivery_id
            given = delivery.state == "admitted" or self._inflight.get(assignee) == key
            if given and not self._sink.withdraw(assignee, key):
                continue
            self._withdrawn.add(key)
            await self._supersede(delivery)

    async def _supersede(self, delivery: DriveDelivery) -> None:
        await self._repo.mark_delivery(
            delivery.delivery_id, "superseded", now=self._clock()
        )
        emit_observation(
            self._observer,
            "drive_delivery_superseded",
            delivery.drive_id,
            {"delivery_id": delivery.delivery_id},
        )

    async def drain(self) -> None:
        """Wait for every in-flight settlement task."""
        await self._drain_settlements()

    async def _run(self) -> None:
        while not self._stopping:
            try:
                if self._scan_callback is not None:
                    await self._scan_callback()
                await self.dispatch_once()
                await self._note_waiting()
                if self._after_round is not None:
                    await self._after_round()
                if self._stop_watching is None:
                    # The storage does not tell of changes.
                    self._rest.look_soon()
            except DriveRepositoryClosedError:
                # Repository closure is a quiescence signal, not a failed round;
                # continuing would only spin on an unavailable executor.
                self._stopping = True
                break
            except Exception as exc:
                # One failed round must not terminate future dispatch.
                logger.error("drive dispatch round failed", error=str(exc))
                self._rest.look_soon()
            await self._rest.over()
        await self._drain_settlements()

    async def _note_waiting(self) -> None:
        """Tell the rest what the deliveries still queued wait for.

        One whose creature is at another delivery, or that finds all places
        taken, waits for a settlement, which calls by itself.
        """
        if self._repo.has_none:
            return
        now = self._clock()
        async with self._repo.transaction() as txn:
            for delivery in await txn.all_deliveries():
                if delivery.state not in QUEUED_STATES:
                    continue
                assignee = delivery.assignee_creature_id
                if delivery.available_at > now:
                    self._rest.look_at(delivery.available_at, assignee)
                    continue
                self._rest.expect(assignee, now)
                if (
                    assignee in self._inflight
                    or len(self._inflight) >= self._config.dispatcher_concurrency
                ):
                    continue
                assignment = await txn.get_assignment(delivery.drive_id)
                if _held_by_another(assignment, self._owner, now):
                    self._rest.look_at(assignment.lease_expires_at)
                else:
                    self._rest.look_when_taken(assignee)

    async def dispatch_once(self) -> None:
        """Claim due deliveries and dispatch them in deterministic order."""
        now = self._clock()
        limit = max(1, self._config.dispatcher_concurrency) * 4
        claimed = await self._repo.claim_deliveries(
            self._owner, limit, lease_seconds=self._lease_seconds, now=now
        )
        self._claimed = {delivery.delivery_id for delivery in claimed}
        try:
            await self._dispatch_claimed(claimed, now)
        finally:
            self._claimed = set()

    async def _dispatch_claimed(
        self, claimed: Iterable[DriveDelivery], now: datetime
    ) -> None:
        prepared: list[
            tuple[DriveDelivery, DriveRecord | None, DriveAssignment | None]
        ] = []
        for delivery in claimed:
            record = await self._repo.get(delivery.drive_id)
            assignment = await self._repo.get_assignment(delivery.drive_id)
            prepared.append((delivery, record, assignment))
        prepared.sort(key=lambda t: schedule_sort_key(_schedule_item(t[0], t[1])))
        dispatched_assignees: set[str] = set()
        for delivery, record, assignment in prepared:
            await self._consider(
                delivery, record, assignment, now, dispatched_assignees
            )
            self._claimed.discard(delivery.delivery_id)

    async def _consider(
        self,
        delivery: DriveDelivery,
        record: DriveRecord | None,
        assignment: DriveAssignment | None,
        now: datetime,
        dispatched_assignees: set[str],
    ) -> None:
        gen = self._readiness_gen(delivery.drive_id)
        if (
            is_delivery_stale(
                delivery, record, assignment, current_readiness_generation=gen
            )
            or (delivery.reason == "ready" and self._awaits_user(record))
            or await self._already_admitted(delivery)
        ):
            # A logical key may reach a creature only once. Stale rows and later
            # physical duplicates are superseded before delivery.
            self._withdrawn.discard(delivery.delivery_id)
            await self._supersede(delivery)
            # The scan of this round still counted it as the next turn of its drive.
            self.notify()
            return
        assignee = delivery.assignee_creature_id
        # One assignee cannot receive overlapping drive admissions.
        if assignee in dispatched_assignees or assignee in self._inflight:
            return
        if len(self._inflight) >= self._config.dispatcher_concurrency:
            emit_observation(
                self._observer,
                "drive_backpressured",
                delivery.drive_id,
                {
                    "reason": "dispatcher_concurrency",
                    "delivery_id": delivery.delivery_id,
                },
            )
            return
        # Consecutive drive turns yield when the assignee has queued non-drive work.
        if (
            self._consecutive.get(assignee, 0)
            >= self._config.max_consecutive_drive_turns
        ):
            if self._sink.has_queued_foreign_work(assignee):
                self._consecutive[assignee] = 0
                emit_observation(
                    self._observer,
                    "drive_yielded",
                    delivery.drive_id,
                    {"assignee": assignee},
                )
                return
        try:
            event = self._build_event(delivery, record, assignment)
        except Exception as exc:
            await self._on_failure(
                delivery,
                DeliveryFailureKind.TRANSIENT,
                f"projection_failed: {exc}",
                now,
            )
            return
        dispatched_assignees.add(assignee)
        await self._dispatch(delivery, assignee, event, now)

    async def _already_admitted(self, delivery: DriveDelivery) -> bool:
        """Return whether this logical delivery already reached the creature.

        Durable logical deduplication permits at-least-once physical attempts
        without admitting the same drive generation twice.
        """
        key = delivery.logical_key()
        for other in await self._repo.list_deliveries(delivery.drive_id):
            if other.delivery_id == delivery.delivery_id:
                continue
            if (
                other.state in ("admitted", "acknowledged")
                and other.logical_key() == key
            ):
                return True
        return False

    async def _dispatch(
        self, delivery: DriveDelivery, assignee: str, event: TriggerEvent, now: datetime
    ) -> None:
        if delivery.delivery_id in self._withdrawn:
            self._withdrawn.discard(delivery.delivery_id)
            return
        if not self._gives:
            return
        self._inflight[assignee] = delivery.delivery_id
        try:
            outcome = await self._sink.deliver(
                assignee, event, delivery_id=delivery.delivery_id
            )
        except Exception as exc:
            self._inflight.pop(assignee, None)
            await self._on_failure(
                delivery, DeliveryFailureKind.TRANSIENT, f"sink_error: {exc}", now
            )
            return
        if not outcome.admitted:
            # A stopped assignee is temporary unavailability, not a failed attempt;
            # return the row to pending for restoration-time redelivery.
            self._inflight.pop(assignee, None)
            if delivery.delivery_id in self._withdrawn:
                self._withdrawn.discard(delivery.delivery_id)
                self.notify()
                return
            self._consecutive[assignee] = 0
            await self._repo.mark_delivery(delivery.delivery_id, "pending", now=now)
            emit_observation(
                self._observer,
                "drive_delivery_deferred",
                delivery.drive_id,
                {"reason": "assignee_stopped", "delivery_id": delivery.delivery_id},
            )
            return
        if outcome.settlement is not None:
            # Before anything is written: a change of the graph finds the turn here.
            ends = asyncio.ensure_future(_resolve_settlement(outcome.settlement))
            self.take_over(RunningTurn(delivery, ends))
        self._noted.clear()
        try:
            await self._repo.mark_delivery(delivery.delivery_id, "admitted", now=now)
            if delivery.delivery_id in self._withdrawn:
                await self._supersede(delivery)
        finally:
            self._noted.set()
        self._consecutive[assignee] = self._consecutive.get(assignee, 0) + 1
        emit_observation(
            self._observer,
            "drive_delivery_admitted",
            delivery.drive_id,
            {"delivery_id": delivery.delivery_id},
        )
        if outcome.settlement is None:
            # Without settlement evidence the admitted row remains uncertain and
            # reconciliation must assume side effects may have occurred.
            self._inflight.pop(assignee, None)

    def take_over(self, turn: RunningTurn) -> None:
        """Settle the delivery of ``turn`` in this repository once it ends."""
        assignee = turn.delivery.assignee_creature_id
        self._inflight[assignee] = turn.delivery.delivery_id
        if turn.withdrawn:
            self._withdrawn.add(turn.delivery.delivery_id)
        self._turns[assignee] = turn
        task = asyncio.create_task(self._settle(turn))
        self._settle_tasks.add(task)
        self._settling[assignee] = task
        task.add_done_callback(self._settle_tasks.discard)

    def give_up_turns(self) -> list[RunningTurn]:
        """Stop waiting for the turns that run; another dispatcher takes them over.

        Nothing more is given until :meth:`give_again`: a delivery that has not reached
        its creature is taken back, and stays claimed.
        """
        self._gives = False
        running = {turn.delivery.delivery_id for turn in self._turns.values()}
        for assignee, key in self._inflight.items():
            if key not in running and self._sink.withdraw(assignee, key):
                self._withdrawn.add(key)
        given = [
            replace(turn, withdrawn=turn.delivery.delivery_id in self._withdrawn)
            for turn in self._turns.values()
        ]
        for task in self._settle_tasks:
            task.cancel()
        return given

    def give_again(self) -> None:
        """Go on after :meth:`give_up_turns`, in a graph that is as it will be."""
        self._gives = True
        self.notify()

    async def wait_settled(self, assignee: str, *, timeout: float = 10.0) -> bool:
        """Wait for the delivery admitted to ``assignee`` to settle.

        Returns whether it has settled; ``True`` when none is admitted.
        """
        task = self._settling.get(assignee)
        if task is None or task.done():
            return True
        await asyncio.wait({task}, timeout=timeout)
        return task.done()

    async def _settle(self, turn: RunningTurn) -> None:
        delivery, assignee = turn.delivery, turn.delivery.assignee_creature_id
        try:
            settlement = await asyncio.shield(turn.ends)
        except Exception as exc:
            # Settlement-source failures are retryable turn errors.
            settlement = Settlement(SettlementStatus.ERROR, {"error": str(exc)})
        await self._noted.wait()
        now = self._clock()
        try:
            if delivery.delivery_id in self._withdrawn:
                self._withdrawn.discard(delivery.delivery_id)
                return
            match settlement.status:
                case SettlementStatus.OK:
                    await self._repo.mark_delivery(
                        delivery.delivery_id,
                        "acknowledged",
                        detail=settlement.detail,
                        now=now,
                    )
                    emit_observation(
                        self._observer,
                        "drive_delivery_acknowledged",
                        delivery.drive_id,
                        {
                            "delivery_id": delivery.delivery_id,
                            "outcome": settlement.detail,
                        },
                    )
                    await self._notify_acknowledged(delivery.drive_id)
                case SettlementStatus.ERROR:
                    await self._on_failure(
                        delivery,
                        DeliveryFailureKind.TURN_ERROR,
                        settlement.detail.get("error", "turn_error"),
                        now,
                    )
                case SettlementStatus.INTERRUPTED:
                    if settlement.detail.get("interrupted_by_user"):
                        await self._repo.mark_delivery(
                            delivery.delivery_id,
                            "acknowledged",
                            reason=USER_INTERRUPTED_REASON,
                            detail=settlement.detail,
                            now=now,
                        )
                        emit_observation(
                            self._observer,
                            "drive_delivery_acknowledged",
                            delivery.drive_id,
                            {
                                "delivery_id": delivery.delivery_id,
                                "outcome": settlement.detail,
                                "ack_reason": USER_INTERRUPTED_REASON,
                            },
                        )
                        await self._notify_user_interrupted(delivery.drive_id)
                    else:
                        await self._on_failure(
                            delivery, DeliveryFailureKind.TRANSIENT, "interrupted", now
                        )
        finally:
            self._inflight.pop(assignee, None)
            self._turns.pop(assignee, None)
            self.notify()

    async def _notify_acknowledged(self, drive_id: str) -> None:
        """Notify readiness after settlement without compromising acknowledgement.

        Continuation evaluation fails open because delivery settlement is already
        authoritative and must not be rolled back by a callback error.
        """
        if self._ack_callback is None:
            return
        try:
            await self._ack_callback(drive_id)
        except Exception as exc:
            logger.warning(
                "post-ack readiness re-evaluation failed",
                drive_id=drive_id,
                error=str(exc),
            )

    async def _notify_user_interrupted(self, drive_id: str) -> None:
        """Let the manager suspend a drive whose turn the user interrupted.

        The acknowledgement is already durable; a failing callback must not
        undo it.
        """
        if self._interrupt_callback is None:
            return
        try:
            await self._interrupt_callback(drive_id)
        except Exception as exc:
            logger.warning(
                "post-interrupt drive pause failed", drive_id=drive_id, error=str(exc)
            )

    def _build_event(
        self,
        delivery: DriveDelivery,
        record: DriveRecord | None,
        assignment: DriveAssignment | None,
    ) -> TriggerEvent:
        reason = delivery.reason
        event_type = _EVENT_TYPE_BY_REASON.get(reason, DRIVE_READY_EVENT)
        projected: dict[str, Any] = {}
        prompt_override: str | None = None
        snapshot = self._snapshot_provider()
        entry = snapshot.for_kind(record.kind) if snapshot and record else None
        if entry is not None and entry.available and record is not None:
            project = getattr(entry.registration, "project_event", None)
            if callable(project):
                projection = project(record, assignment, reason)
                if projection is not None:
                    projected = dict(getattr(projection, "context", {}) or {})
                    prompt_override = getattr(projection, "prompt_override", None)
                    if json_bytes(projected) > self._config.presentation_max_bytes:
                        raise ValueError("projected view exceeds presentation budget")
        context = {
            "drive_id": record.drive_id if record else delivery.drive_id,
            "drive_kind": record.kind if record else None,
            "drive_revision": delivery.drive_revision,
            "lifecycle_epoch": delivery.lifecycle_epoch,
            "delivery_id": delivery.delivery_id,
            "assignment_id": delivery.assignment_id,
            "delivery_reason": reason,
            # Registration context is namespaced so bounded presentation data
            # cannot overwrite framework-owned identity fields.
            "drive": projected,
        }
        if not prompt_override and record is not None:
            prompt_override = _work_of(record)
        if reason == "recovery":
            prompt_override = (
                RECOVERY_WARNING
                if not prompt_override
                else f"{RECOVERY_WARNING}\n\n{prompt_override}"
            )
        return TriggerEvent(
            type=event_type,
            content="",
            context=context,
            prompt_override=prompt_override,
            stackable=False,
        )

    async def _drain_settlements(self) -> None:
        for assignee, turn in self._turns.items():
            if self._leaves_turns and not turn.ends.done():
                self._settling[assignee].cancel()
        tasks = list(self._settle_tasks)
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _release_claims(self) -> None:
        """Release this dispatcher's unadmitted claims and assignment leases."""
        async with self._repo.transaction() as txn:
            now = self._clock()
            mutation = Mutation()
            leased: set[str] = set()
            for record in await txn.all_drives():
                assignment = await txn.get_assignment(record.drive_id)
                if assignment is not None and assignment.lease_owner == self._owner:
                    leased.add(record.drive_id)
                    mutation.assignments.append(
                        replace(
                            assignment,
                            lease_owner=None,
                            lease_expires_at=None,
                            updated_at=now,
                        )
                    )
            for delivery in await txn.all_deliveries():
                if delivery.state == _CLAIMED_STATE and delivery.drive_id in leased:
                    mutation.deliveries.append(replace(delivery, state="pending"))
            if mutation.assignments or mutation.deliveries:
                await txn.apply(mutation)


def _held_by_another(
    assignment: DriveAssignment | None, owner: str, now: datetime
) -> bool:
    return (
        assignment is not None
        and assignment.lease_expires_at is not None
        and assignment.lease_expires_at > now
        and assignment.lease_owner != owner
    )


def _work_of(record: DriveRecord) -> str:
    """What a creature reads of a drive whose kind has no text of its own."""
    lines = [f"Drive {record.drive_id} is yours to work on: {record.title}"]
    if record.spec:
        spec = json.dumps(record.spec, ensure_ascii=False, indent=1, default=str)
        if len(spec) > _SPEC_CHARS:
            spec = spec[:_SPEC_CHARS] + "\n... (drive_status shows all of it)"
        lines.append(spec)
    return "\n".join(lines)


def _schedule_item(
    delivery: DriveDelivery, record: DriveRecord | None
) -> DriveScheduleItem:
    """Build deterministic scheduling input for a delivery.

    A missing drive uses priority zero and delivery timing; stale validation will
    supersede it before admission.
    """
    priority = record.priority if record is not None else 0
    created_at = record.created_at if record is not None else delivery.created_at
    return DriveScheduleItem(
        drive_id=delivery.drive_id,
        available_at=delivery.available_at,
        priority=priority,
        created_at=created_at,
        last_delivered_at=delivery.admitted_at,
    )


async def _resolve_settlement(source: SettlementSource) -> Settlement:
    if source is None:
        return Settlement(SettlementStatus.OK)
    awaitable = source() if callable(source) else source
    return await awaitable
