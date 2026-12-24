"""Inspect and mutate Drive records with revision-checked state transitions."""

import json
from typing import Any

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.command_words.drive import last_change
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
    ui_info_panel,
    ui_list,
    ui_text,
)
from kohakuterrarium.terrarium.drive.errors import (
    DriveConflictError,
    DriveError,
    DriveIdempotencyConflictError,
    DriveNotFoundError,
    DrivePermissionError,
    DriveRegistrationDisabledError,
    DriveRegistrationIncompatibleError,
    DriveRegistrationNotFoundError,
)
from kohakuterrarium.terrarium.drive.models import ActorRef
from kohakuterrarium.terrarium.drive.standing import standing_word, stop_text

_SUBCOMMANDS = frozenset(
    {"list", "show", "create", "pause", "resume", "wake", "cancel", "progress"}
)
_DONE = {
    "pause": "Drive paused",
    "resume": "Drive resumed",
    "cancel": "Drive cancelled",
}
_TRANSITIONS = {"pause": "paused", "resume": "active", "cancel": "cancelled"}


async def _drive_call(name: str, *args, **kwargs):
    from kohakuterrarium.studio.sessions.drives import drives

    return await getattr(drives, name)(*args, **kwargs)


_USAGE = (
    "/drives list [--mine|--assigned|--graph] [--status active,blocked] | "
    "show <id> | create --kind K --title T [--scope graph|creature] | "
    "pause|resume|wake|cancel <id> --revision N | progress <id> <summary>"
)


class _Unavailable(Exception):
    """Indicate that the command lacks a usable Drive runtime or creature."""


@register_user_command("drives")
class DrivesCommand(BaseUserCommand):
    """Inspect and mutate Drive records through the focused creature's service."""

    name = "drives"
    aliases: list[str] = []
    description = "Inspect + manage Drive records (list/show/create/pause/…)"
    layer = CommandLayer.AGENT
    # Engine context is required to identify the focused creature and principal.
    needs_engine = True

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        tokens = (args or "").strip().split(None, 1)
        sub = tokens[0].lower() if tokens else "list"
        rest = tokens[1] if len(tokens) > 1 else ""
        if sub not in _SUBCOMMANDS:
            return UserCommandResult(error=say.usage(_USAGE))
        try:
            ctx = _resolve(context)
            return await self._dispatch(sub, rest, ctx)
        except _Unavailable as exc:
            return UserCommandResult(error=str(exc))
        except DriveError as exc:
            return UserCommandResult(error=_error_text(say, exc))

    async def _dispatch(
        self, sub: str, rest: str, ctx: "_Resolved"
    ) -> UserCommandResult:
        match sub:
            case "list":
                return await self._list(rest, ctx)
            case "show":
                return await self._show(rest.strip(), ctx)
            case "create":
                return await self._create(rest, ctx)
            case "progress":
                return await self._progress(rest, ctx)
            case _:
                return await self._transition(sub, rest, ctx)

    async def _list(self, rest: str, ctx: "_Resolved") -> UserCommandResult:
        flags, _ = _parse_flags(rest)
        graph_id = await _graph_of(ctx, ctx.creature_id)
        assignee = ctx.creature_id if "assigned" in flags else None
        rows = await _drive_call(
            "list_records",
            ctx.service,
            graph_id=graph_id,
            actor=ctx.principal,
            is_privileged=ctx.is_operator,
            statuses=flags.get("status"),
            kinds=flags.get("kind"),
            mine="mine" in flags,
            assignee_creature_id=assignee,
        )
        if not rows:
            return UserCommandResult(output=ctx.say("No drives in this graph."))
        items = [
            {
                "label": f"{r['title']} [{standing_word(r)}]",
                "description": (
                    f"id={r['drive_id']} {ctx.say('owner')}={r['owner']} "
                    f"{ctx.say('assignee')}={r.get('assignee_creature_id') or '-'}"
                ),
            }
            for r in rows
        ]
        return UserCommandResult(
            output=_rows_text(ctx.say, rows), data=ui_list(ctx.say("Drives"), items)
        )

    async def _show(self, drive_id: str, ctx: "_Resolved") -> UserCommandResult:
        if not drive_id:
            return UserCommandResult(error=ctx.say.usage("/drives show <id>"))
        record = await _drive_call(
            "get_record",
            ctx.service,
            drive_id,
            actor=ctx.principal,
            is_privileged=ctx.is_operator,
        )
        if record is None:
            return UserCommandResult(
                error=ctx.say("no such drive: {name}", name=drive_id)
            )
        return _panel(ctx.say, "Drive", record)

    async def _create(self, rest: str, ctx: "_Resolved") -> UserCommandResult:
        flags, _ = _parse_flags(rest)
        if not flags.get("kind") or not flags.get("title"):
            return UserCommandResult(
                error=ctx.say.usage(
                    "/drives create --kind K --title T [--scope graph|creature]"
                )
            )
        graph_id = await _graph_of(ctx, ctx.creature_id)
        body: dict[str, Any] = {
            "kind": flags["kind"],
            "title": flags["title"],
            "scope_type": flags.get("scope", "graph"),
        }
        if "priority" in flags:
            body["priority"] = _int_flag(ctx.say, flags["priority"], "priority")
        if "spec-json" in flags:
            body["spec"] = _json_flag(ctx.say, flags["spec-json"], "spec-json")
        record = await _drive_call(
            "create_record",
            ctx.service,
            graph_id=graph_id,
            actor=ctx.principal,
            body=body,
            is_privileged=ctx.is_operator,
            operator=ctx.is_operator,
        )
        return _panel(ctx.say, "Drive created", record)

    async def _transition(
        self, sub: str, rest: str, ctx: "_Resolved"
    ) -> UserCommandResult:
        flags, positional = _parse_flags(rest)
        drive_id = positional[0] if positional else ""
        if not drive_id:
            return UserCommandResult(
                error=ctx.say.usage(f"/drives {sub} <id> --revision N")
            )
        if sub == "wake":
            record = await _drive_call(
                "wake_record",
                ctx.service,
                drive_id,
                actor=ctx.principal,
                expected_revision=_opt_int(ctx.say, flags.get("revision"), "revision"),
                is_privileged=ctx.is_operator,
            )
            return _panel(ctx.say, "Drive woken", record)
        revision = _require_revision(ctx.say, flags)
        record = await _drive_call(
            "transition_record",
            ctx.service,
            drive_id,
            target_status=_TRANSITIONS[sub],
            expected_revision=revision,
            actor=ctx.principal,
            is_privileged=ctx.is_operator,
        )
        return _panel(ctx.say, _DONE[sub], record)

    async def _progress(self, rest: str, ctx: "_Resolved") -> UserCommandResult:
        parts = rest.split(None, 1)
        if len(parts) < 2 or not parts[1].strip():
            return UserCommandResult(
                error=ctx.say.usage("/drives progress <id> <summary>")
            )
        drive_id, summary = parts[0], parts[1].strip()
        await _drive_call(
            "report_progress_record",
            ctx.service,
            drive_id,
            summary=summary,
            evidence=None,
            actor=ctx.principal,
            is_privileged=ctx.is_operator,
        )
        said = ctx.say("recorded progress on {name}", name=drive_id)
        return UserCommandResult(output=said, data=ui_text(said))


class _Resolved:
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
    # The dispatch-provided service avoids a circular dependency on
    # ``terrarium.service`` from this eagerly loaded command module.
    service = extra.get("service") or extra.get("drive_service")
    if service is None:
        raise _Unavailable(
            say(
                "/drives needs a running terrarium service; none is available in "
                "this context"
            )
        )
    creature_id = extra.get("creature_id") or ""
    if not creature_id:
        raise _Unavailable(say("/drives has no focused creature to act on"))
    principal = _principal(extra.get("principal"))
    # Privilege must be asserted by a trusted adapter; absent context is unprivileged.
    is_operator = bool(extra.get("is_operator", False))
    return _Resolved(service, creature_id, principal, is_operator, say)


def _principal(raw: Any) -> ActorRef:
    if isinstance(raw, ActorRef):
        return raw
    if isinstance(raw, str) and raw:
        return ActorRef.parse(raw)
    return ActorRef("user", "local")


async def _graph_of(ctx: _Resolved, creature_id: str) -> str:
    info = await ctx.service.get_creature_info(creature_id)
    if info is None:
        raise _Unavailable(ctx.say("unknown creature: {name}", name=creature_id))
    return info.graph_id


def _parse_flags(rest: str) -> tuple[dict[str, str], list[str]]:
    """Split ``--key value`` / bare ``--flag`` options from positional args.

    A bare flag (``--mine``) maps to ``""``; a value flag consumes the next
    token unless it is itself a flag.
    """
    flags: dict[str, str] = {}
    positional: list[str] = []
    tokens = rest.split()
    idx = 0
    while idx < len(tokens):
        token = tokens[idx]
        if token.startswith("--"):
            key = token[2:]
            if idx + 1 < len(tokens) and not tokens[idx + 1].startswith("--"):
                flags[key] = tokens[idx + 1]
                idx += 2
            else:
                flags[key] = ""
                idx += 1
        else:
            positional.append(token)
            idx += 1
    return flags, positional


def _require_revision(say: Say, flags: dict[str, str]) -> int:
    if "revision" not in flags or flags["revision"] == "":
        raise _Unavailable(
            say("this mutation needs --revision N; run /drives show <id> to read it")
        )
    return _int_flag(say, flags["revision"], "revision")


def _opt_int(say: Say, value: str | None, name: str) -> int | None:
    if value is None or value == "":
        return None
    return _int_flag(say, value, name)


def _int_flag(say: Say, value: str, name: str) -> int:
    try:
        return int(value)
    except ValueError as exc:
        raise _Unavailable(
            say("--{name} must be an integer, got {value!r}", name=name, value=value)
        ) from exc


def _json_flag(say: Say, value: str, name: str) -> dict[str, Any]:
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as exc:
        raise _Unavailable(
            say("--{name} must be valid JSON: {error}", name=name, error=exc)
        ) from exc
    if not isinstance(parsed, dict):
        raise _Unavailable(say("--{name} must be a JSON object", name=name))
    return parsed


def _panel(say: Say, title: str, record: dict[str, Any]) -> UserCommandResult:
    title = say(title)
    changed = last_change(say, record.get("status_change"))
    fields = [
        {"key": "id", "value": record.get("drive_id", "")},
        {"key": say("title"), "value": record.get("title", "")},
        {"key": say("status"), "value": say(standing_word(record))},
        *_stopped(say, record.get("stopped")),
        {"key": say("last change"), "value": changed},
        {"key": say("revision"), "value": str(record.get("revision", ""))},
        {"key": say("kind"), "value": record.get("kind", "")},
        {"key": say("owner"), "value": record.get("owner", "")},
        {"key": say("assignee"), "value": record.get("assignee_creature_id") or "-"},
        {
            "key": say("scope"),
            "value": f"{record.get('scope_type', '')}:{record.get('scope_id', '')}",
        },
        {"key": say("availability"), "value": record.get("availability", "")},
        {"key": say("priority"), "value": str(record.get("priority", ""))},
    ]
    text = (
        f"{title}: {record.get('drive_id', '')} "
        f"[{record.get('status', '')}] rev {record.get('revision', '')} — "
        f"{record.get('title', '')}"
    )
    return UserCommandResult(output=text, data=ui_info_panel(title, fields))


def _stopped(say: Say, stopped: dict[str, Any] | None) -> list[dict[str, str]]:
    """Why a drive has no next turn, and what came of it."""
    if not stopped:
        return []
    fields = [{"key": say("reason"), "value": stop_text(stopped, say)}]
    if stopped["last"]:
        fields.append({"key": say("last result"), "value": stopped["last"]})
    return fields


def _rows_text(say: Say, rows: list[dict[str, Any]]) -> str:
    lines = [f"{say('Drives')}:"]
    for r in rows:
        lines.append(
            f"  {r['drive_id']}  [{standing_word(r)}]  rev {r['revision']}  {r['title']}"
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
        return say("registration unavailable: {error}", error=exc)
    if isinstance(exc, (DriveConflictError, DriveIdempotencyConflictError)):
        return say(
            "conflict: {error}; run /drives show <id> to refetch the revision",
            error=exc,
        )
    if isinstance(exc, DrivePermissionError):
        return say("permission denied: {error}", error=exc)
    if isinstance(exc, DriveNotFoundError):
        return say("no such drive: {name}", name=exc)
    return say("drive error: {error}", error=exc)


__all__ = ["DrivesCommand"]
