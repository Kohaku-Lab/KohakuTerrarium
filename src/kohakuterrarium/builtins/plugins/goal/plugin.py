"""Adapt the generic Drive runtime into Goal guidance and a ``/goal`` command.

The plugin owns no Goal state and does not enable Goal drive registration.
Command reads and mutations always use the live Drive service resolved from the
trusted user-command context.
"""

from typing import Any

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.command_words.drive import last_change
from kohakuterrarium.core.tools.gate import all_put_aside
from kohakuterrarium.modules.plugin.base import BasePlugin, PluginContext
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
    ui_info_panel,
    ui_list,
)
from kohakuterrarium.terrarium.drive.errors import (
    DriveBackpressureError,
    DriveConflictError,
    DriveError,
    DriveIdempotencyConflictError,
    DriveNotFoundError,
    DrivePermissionError,
    DriveRegistrationDisabledError,
    DriveRegistrationIncompatibleError,
    DriveRegistrationNotFoundError,
    DriveTransitionError,
)
from kohakuterrarium.terrarium.drive.goal import (
    DEFAULT_AUTONOMY,
    GoalSpecError,
    build_goal_spec,
)
from kohakuterrarium.terrarium.drive.models import ActorRef, DriveStatus
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest
from kohakuterrarium.terrarium.drive.status_change import change_to_dict
from kohakuterrarium.terrarium.drive.tools.self_service import SELF_SERVICE_TOOL_NAMES
from kohakuterrarium.terrarium.service.service import LocalTerrariumService

# Current objectives arrive through Drive events, so the static prompt only
# explains durable completion and budget semantics.
_PLUGIN_PROMPT = (
    "You may be assigned durable Goal drives. A Goal is a continuing "
    "commitment, not a one-shot request: pursue it across turns, report "
    "material progress with evidence, and propose completion with evidence "
    "rather than asserting it. Completion is authoritative only through the "
    "goal's completion policy — a user_confirm goal completes only when the "
    "human confirms via /goal complete. If a budget is exhausted, stop pursuit "
    "and report the state — a budget never means success; once its owner "
    "raised it, wake the goal. When a Goal event starts a turn, its "
    "objective and ID are already in that event: act directly instead of calling "
    "drive_status or group_drive just to rediscover the assigned Goal."
)


class GoalPlugin(BasePlugin):
    """Contributes the ``/goal`` command + Goal completion-semantics prompt."""

    name = "goal"
    description = "Optional /goal command + Goal prompt guidance over Drive."
    priority = 50

    def contribute_user_commands(self) -> dict[str, Any]:
        return {"goal": GoalCommand()}

    def get_prompt_content(self, context: PluginContext) -> str | None:
        if all_put_aside(context.host_agent, SELF_SERVICE_TOOL_NAMES):
            return None
        return _PLUGIN_PROMPT


_SUBCOMMANDS = frozenset(
    {"set", "show", "list", "pause", "resume", "cancel", "complete", "assign"}
)
_TERMINAL = frozenset(
    {
        DriveStatus.COMPLETED,
        DriveStatus.FAILED,
        DriveStatus.CANCELLED,
        DriveStatus.RETIRED,
    }
)
_LIVE = frozenset(DriveStatus) - _TERMINAL
# Resume also covers an active goal: a manual goal that finished its turn is
# still active and needs a wake for the next one.
_ELIGIBLE_STATUSES = {
    "pause": frozenset({DriveStatus.ACTIVE, DriveStatus.WAITING, DriveStatus.BLOCKED}),
    "resume": frozenset(
        {
            DriveStatus.ACTIVE,
            DriveStatus.WAITING,
            DriveStatus.BLOCKED,
            DriveStatus.PAUSED,
        }
    ),
    "cancel": _LIVE,
    "complete": frozenset({DriveStatus.ACTIVE, DriveStatus.PAUSED}),
}
# Named by its id, a cancelled goal starts again too.
_ELIGIBLE_BY_ID = _ELIGIBLE_STATUSES | {
    "resume": _ELIGIBLE_STATUSES["resume"] | {DriveStatus.CANCELLED}
}
_TRANSITION_TARGETS = {
    "pause": DriveStatus.PAUSED,
    "resume": DriveStatus.ACTIVE,
    "cancel": DriveStatus.CANCELLED,
}
_TRANSITION_TITLES = {
    "pause": "Drive paused",
    "resume": "Drive resumed",
    "cancel": "Drive cancelled",
}
_SET_FLAG_KEYS = frozenset({"autonomy", "policy", "criteria"})
_USAGE = (
    "/goal set [autonomy=manual|continue_when_ready] [policy=...] "
    "[criteria=a;b] <objective> | show [id] | list | pause [id] | "
    "resume [id] | cancel [id] | complete [id] | assign <id> <creature>"
)
_USAGE_NOTE = (
    "list shows live drives with a goal in the graph; show <id> can display "
    "finished ones too; actions without an id select an eligible live drive on "
    "the focused creature; resume wakes a manual drive for its next turn, and "
    "resume <id> starts a cancelled one again"
)


class _GoalUnavailable(Exception):
    """The Drive runtime / focused creature / goal registration is unusable."""


class GoalCommand(BaseUserCommand):
    """Manage Goal-kind drives through the trusted user-command context."""

    name = "goal"
    aliases: list[str] = []
    description = "Manage drives with a goal (set/show/list/pause/…)"
    layer = CommandLayer.AGENT
    # Dispatch requires the engine service and focused creature in the context.
    needs_engine = True
    override = False

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        tokens = (args or "").strip().split(None, 1)
        sub = tokens[0].lower() if tokens else "show"
        rest = tokens[1] if len(tokens) > 1 else ""
        if sub not in _SUBCOMMANDS:
            return UserCommandResult(error=f"{say.usage(_USAGE)}\n{say(_USAGE_NOTE)}")
        try:
            resolved = _resolve(context)
        except _GoalUnavailable as exc:
            return UserCommandResult(error=str(exc))
        try:
            return await self._dispatch(sub, rest, resolved)
        except _GoalUnavailable as exc:
            return UserCommandResult(error=str(exc))
        except DriveError as exc:
            return UserCommandResult(error=_error_text(say, exc))

    async def _dispatch(
        self, sub: str, rest: str, ctx: "_Resolved"
    ) -> UserCommandResult:
        match sub:
            case "set":
                return await self._set(rest, ctx)
            case "list":
                return await self._list(ctx)
            case "show":
                return await self._show(rest.strip(), ctx)
            case "assign":
                return await self._assign(rest, ctx)
            case "complete":
                return await self._complete(rest.strip(), ctx)
            case _:  # Remaining commands share transition handling.
                return await self._transition(sub, rest.strip(), ctx)

    async def _set(self, rest: str, ctx: "_Resolved") -> UserCommandResult:
        opts, objective = _parse_set(rest)
        if not objective:
            return UserCommandResult(error=ctx.say.usage("/goal set <objective>"))
        try:
            spec = build_goal_spec(
                objective,
                success_criteria=_split_criteria(opts.get("criteria")),
                completion_policy=opts.get("policy", "self_propose"),
                autonomy=opts.get("autonomy", DEFAULT_AUTONOMY),
            )
        except GoalSpecError as exc:
            return UserCommandResult(error=ctx.say("invalid goal: {error}", error=exc))
        graph_id = await _graph_of(ctx, ctx.creature_id)
        others = [v for v in await _list_goals(ctx) if v.record.status in _LIVE]
        request = CreateDriveRequest(
            kind="goal",
            title=objective[:120],
            scope_type="graph",
            scope_id=graph_id,
            owner=ctx.principal,
            owner_scope="actor",
            created_by=ctx.principal,
            spec=spec,
            assignee_creature_id=ctx.creature_id,
        )
        # Assigning a newly created drive to a creature requires explicit graph
        # authority from the trusted operator context, never creature privilege.
        view = await ctx.service.create_drive(
            request,
            graph_id=graph_id,
            actor=ctx.principal,
            operator=ctx.is_operator,
        )
        await ctx.service.wake_drive(
            view.record.drive_id,
            actor=ctx.principal,
            expected_revision=view.record.revision,
            is_privileged=False,
        )
        result = _panel(ctx.say, "Drive created", view)
        return _with_notes(ctx.say, result, _set_notes(ctx.say, spec, others))

    async def _list(self, ctx: "_Resolved") -> UserCommandResult:
        views = [
            view
            for view in await _list_goals(ctx, graph_wide=True)
            if view.record.status in _LIVE
        ]
        if not views:
            return UserCommandResult(
                output=ctx.say("No live drives with a goal in this graph.")
            )
        items = [
            {
                "label": f"{v.record.title} [{ctx.say('status')}: {v.record.status.value}]",
                "description": (
                    f"id={v.record.drive_id} "
                    f"{ctx.say('owner')}={v.record.owner.format()} "
                    f"{ctx.say('assignee')}={_assignee_of(v)}"
                ),
            }
            for v in views
        ]
        return UserCommandResult(
            output=_list_text(ctx.say, views),
            data=ui_list(ctx.say("Drives"), items),
        )

    async def _show(self, drive_id: str, ctx: "_Resolved") -> UserCommandResult:
        view = await _select(ctx, drive_id)
        if view is None:
            return UserCommandResult(
                output=ctx.say("No live drive with a goal for this creature.")
            )
        return _panel(ctx.say, "Drive", view)

    async def _transition(
        self, sub: str, drive_id: str, ctx: "_Resolved"
    ) -> UserCommandResult:
        view = await _select_eligible(ctx, drive_id, sub)
        if view is None:
            return _no_eligible_goal(ctx.say, sub)
        # The authenticated owner can manage lifecycle without operator elevation;
        # an operator user also manages goals created by their creatures.
        elevated = ctx.is_operator and view.record.owner != ctx.principal
        if sub == "resume":
            updated = await _resume(ctx, view, elevated)
        else:
            updated = await ctx.service.transition_drive(
                view.record.drive_id,
                _TRANSITION_TARGETS[sub],
                expected_revision=view.record.revision,
                actor=ctx.principal,
                is_privileged=elevated,
            )
        return _panel(ctx.say, _TRANSITION_TITLES[sub], updated)

    async def _complete(self, drive_id: str, ctx: "_Resolved") -> UserCommandResult:
        view = await _select_eligible(ctx, drive_id, "complete")
        if view is None:
            return _no_eligible_goal(ctx.say, "complete")
        # Completion is proposed with owner evidence; the registration applies
        # the drive's configured completion policy. An operator user may also
        # complete goals created by their creatures.
        elevated = ctx.is_operator and view.record.owner != ctx.principal
        try:
            result = await ctx.service.propose_drive_transition(
                view.record.drive_id,
                DriveStatus.COMPLETED,
                actor=ctx.principal,
                evidence={"confirmed_by": ctx.principal.format()},
                expected_revision=view.record.revision,
                is_privileged=elevated,
            )
        except DriveTransitionError as exc:
            return UserCommandResult(
                error=ctx.say("completion rejected: {error}", error=exc)
            )
        if isinstance(result, dict) and result.get("pending"):
            approved = await ctx.service.approve_drive_proposal(
                str(result.get("proposal_id")),
                actor=ctx.principal,
                operator=ctx.is_operator,
            )
            return _panel(ctx.say, "Drive completed", approved)
        return _panel(ctx.say, "Drive completed", result)

    async def _assign(self, rest: str, ctx: "_Resolved") -> UserCommandResult:
        parts = rest.split()
        if len(parts) < 2:
            return UserCommandResult(
                error=ctx.say.usage("/goal assign <id> <creature>")
            )
        drive_id, target_creature = parts[0], parts[1]
        target_graph = await _graph_of(ctx, target_creature)
        current = await ctx.service.get_drive(
            drive_id, actor=ctx.principal, is_privileged=False
        )
        if current is None:
            return UserCommandResult(
                error=ctx.say("no such drive: {name}", name=drive_id)
            )
        _require_goal(ctx.say, current, drive_id)
        # Reassignment crosses graph membership and requires operator authority.
        view = await ctx.service.assign_drive(
            drive_id,
            target_creature,
            target_graph,
            expected_revision=current.record.revision,
            actor=ctx.principal,
            operator=ctx.is_operator,
        )
        return _panel(ctx.say, "Drive assigned to {name}", view, name=target_creature)


class _Resolved:
    """Hold the trusted service, actor, creature, and operator authority."""

    __slots__ = ("service", "creature_id", "principal", "is_operator", "say")

    def __init__(
        self,
        service: Any,
        creature_id: str,
        principal: ActorRef,
        is_operator: bool,
        say: Say,
    ) -> None:
        self.service = service
        self.creature_id = creature_id
        self.principal = principal
        self.is_operator = is_operator
        self.say = say


def _resolve(context: UserCommandContext) -> _Resolved:
    say = Say.to(context)
    extra = context.extra or {}
    service = extra.get("service") or extra.get("drive_service")
    if service is None and extra.get("engine") is not None:
        service = LocalTerrariumService(extra["engine"])
    if service is None:
        raise _GoalUnavailable(
            say("/goal needs a running terrarium; none is available in this context")
        )
    creature_id = extra.get("creature_id") or ""
    if not creature_id:
        raise _GoalUnavailable(say("/goal has no focused creature to act on"))
    principal = _principal(say, extra.get("principal"))
    # Missing authority must never become an implicit operator grant.
    is_operator = bool(extra.get("is_operator", False))
    return _Resolved(service, creature_id, principal, is_operator, say)


def _principal(say: Say, raw: Any) -> ActorRef:
    if isinstance(raw, ActorRef):
        if raw.kind != "user":
            # Goal commands act only as the authenticated human owner.
            raise _GoalUnavailable(say("/goal principal must be a user actor"))
        return raw
    if isinstance(raw, str) and raw:
        actor = ActorRef.parse(raw)
        if actor.kind != "user":
            raise _GoalUnavailable(say("/goal principal must be a user actor"))
        return actor
    return ActorRef("user", "local")


async def _graph_of(ctx: _Resolved, creature_id: str) -> str:
    info = await ctx.service.get_creature_info(creature_id)
    if info is None:
        raise _GoalUnavailable(ctx.say("unknown creature: {name}", name=creature_id))
    return info.graph_id


async def _list_goals(ctx: _Resolved, *, graph_wide: bool = False) -> list[Any]:
    """List goals assigned to the focused creature, or every goal in its graph."""
    # Service authorization limits plain-user reads to owned or assigned records.
    if graph_wide:
        views = await ctx.service.list_drives(
            actor=ctx.principal,
            graph_id=await _graph_of(ctx, ctx.creature_id),
            kinds=frozenset({"goal"}),
            is_privileged=False,
        )
    else:
        views = await ctx.service.list_drives(
            actor=ctx.principal,
            assignee_creature_id=ctx.creature_id,
            kinds=frozenset({"goal"}),
            is_privileged=False,
        )
    return list(views)


async def _resume(ctx: _Resolved, view: Any, elevated: bool) -> Any:
    """Make a goal run again, or give an active one its next turn."""
    record = view.record
    known = {
        "expected_revision": record.revision,
        "actor": ctx.principal,
        "is_privileged": elevated,
    }
    if record.status is DriveStatus.ACTIVE:
        return await ctx.service.wake_drive(record.drive_id, **known)
    return await ctx.service.transition_drive(
        record.drive_id, DriveStatus.ACTIVE, **known
    )


def _assignee_of(view: Any) -> str:
    return getattr(view, "assignee_creature_id", None) or "-"


def _set_notes(say: Say, spec: dict[str, Any], others: list[Any]) -> list[str]:
    notes: list[str] = []
    if spec.get("autonomy") == "manual":
        notes.append(say("autonomy=manual: one turn now; /goal resume wakes the next"))
    if others:
        listed = ", ".join(
            f"{v.record.drive_id} [{v.record.status.value}]" for v in others[:5]
        )
        more = " " + say("(+{n} more)", n=len(others) - 5) if len(others) > 5 else ""
        notes.append(
            say.many(
                len(others),
                "{n} other live drive stays assigned here: {drives}; "
                "pause or cancel it with /goal pause|cancel <id>",
                "{n} other live drives stay assigned here: {drives}; "
                "pause or cancel them with /goal pause|cancel <id>",
                drives=listed + more,
            )
        )
    return notes


def _with_notes(
    say: Say, result: UserCommandResult, notes: list[str]
) -> UserCommandResult:
    if not notes:
        return result
    text = "\n".join(
        [result.output or "", *(say("note: {text}", text=n) for n in notes)]
    )
    return UserCommandResult(output=text, data=result.data)


def _require_goal(say: Say, view: Any, drive_id: str) -> Any:
    """Reject explicitly addressed drives that are not Goal-kind."""
    if view is not None and getattr(view.record, "kind", None) != "goal":
        raise _GoalUnavailable(
            say(
                "drive {name} has no goal (kind={kind!r}); use /drives for it",
                name=drive_id,
                kind=getattr(view.record, "kind", None),
            )
        )
    return view


async def _select(ctx: _Resolved, drive_id: str) -> Any | None:
    """Resolve an explicit goal or the newest live goal for the creature."""
    if drive_id:
        view = await ctx.service.get_drive(
            drive_id, actor=ctx.principal, is_privileged=False
        )
        return _require_goal(ctx.say, view, drive_id)
    return await _select_latest(ctx, _LIVE)


async def _select_eligible(ctx: _Resolved, drive_id: str, action: str) -> Any | None:
    """Select a goal whose current status permits ``action``."""
    if drive_id:
        eligible = _ELIGIBLE_BY_ID[action]
        view = await _select(ctx, drive_id)
        if view is None:
            return None
        if view.record.status not in eligible:
            allowed = ", ".join(sorted(status.value for status in eligible))
            raise _GoalUnavailable(
                ctx.say(
                    "cannot {action} drive {name}: status is {status}; "
                    "eligible statuses: {allowed}",
                    action=action,
                    name=drive_id,
                    status=view.record.status.value,
                    allowed=allowed,
                )
            )
        return view
    return await _select_latest(ctx, _ELIGIBLE_STATUSES[action])


async def _select_latest(
    ctx: _Resolved, statuses: frozenset[DriveStatus]
) -> Any | None:
    matches = [
        view for view in await _list_goals(ctx) if view.record.status in statuses
    ]
    if not matches:
        return None
    matches.sort(key=lambda view: view.record.created_at)
    return matches[-1]


def _no_eligible_goal(say: Say, action: str) -> UserCommandResult:
    allowed = ", ".join(sorted(status.value for status in _ELIGIBLE_STATUSES[action]))
    return UserCommandResult(
        error=say(
            "no drive eligible to {action} (statuses: {allowed}; give an id)",
            action=action,
            allowed=allowed,
        )
    )


def _parse_set(rest: str) -> tuple[dict[str, str], str]:
    """Split leading ``key=value`` flags from the free-text objective."""
    opts: dict[str, str] = {}
    words = rest.split()
    idx = 0
    while idx < len(words) and "=" in words[idx]:
        key, _, value = words[idx].partition("=")
        if key not in _SET_FLAG_KEYS:
            break
        opts[key] = value
        idx += 1
    return opts, " ".join(words[idx:]).strip()


def _split_criteria(raw: str | None) -> list[str]:
    if not raw:
        return []
    parts = raw.replace(";", ",").split(",")
    return [p.strip() for p in parts if p.strip()]


def _panel(say: Say, title: str, view: Any, **values: str) -> UserCommandResult:
    title = say(title, **values)
    record = view.record
    spec = record.spec if isinstance(record.spec, dict) else {}
    changed = last_change(say, change_to_dict(record))
    fields = [
        {"key": "id", "value": record.drive_id},
        {"key": say("objective"), "value": str(spec.get("objective", record.title))},
        {"key": say("status"), "value": record.status.value},
        {"key": say("last change"), "value": changed},
        {"key": say("revision"), "value": str(record.revision)},
        {"key": say("owner"), "value": record.owner.format()},
        {"key": say("assignee"), "value": view.assignee_creature_id or "-"},
        {"key": say("autonomy"), "value": str(spec.get("autonomy", "-"))},
        {"key": say("completion"), "value": str(spec.get("completion_policy", "-"))},
    ]
    text = (
        f"{title}: {record.drive_id} [{say('status')}: {record.status.value}] — "
        f"{record.title}"
    )
    return UserCommandResult(output=text, data=ui_info_panel(title, fields))


def _list_text(say: Say, views: list[Any]) -> str:
    lines = [f"{say('Drives')}:"]
    for v in views:
        lines.append(
            f"  {v.record.drive_id}  [{say('status')}: {v.record.status.value}]  "
            f"{v.record.title}  → {_assignee_of(v)}"
        )
    return "\n".join(lines)


def _error_text(say: Say, exc: DriveError) -> str:
    if isinstance(
        exc,
        (
            DriveRegistrationDisabledError,
            DriveRegistrationIncompatibleError,
            DriveRegistrationNotFoundError,
        ),
    ):
        return say(
            "drives with a goal are not enabled on this terrarium; "
            "enable them in Drive settings"
        )
    if isinstance(exc, DriveBackpressureError):
        return say(
            "at the drive limit: {error}; pause or cancel a live drive "
            "(/goal list, then /goal pause|cancel <id>) before setting another",
            error=exc,
        )
    if isinstance(exc, (DriveConflictError, DriveIdempotencyConflictError)):
        return say("conflict: {error}; refresh and retry", error=exc)
    if isinstance(exc, DrivePermissionError):
        return say("permission denied: {error}", error=exc)
    if isinstance(exc, DriveNotFoundError):
        return say("no such drive: {name}", name=exc)
    return say("drive error: {error}", error=exc)


__all__ = ["GoalCommand", "GoalPlugin"]
