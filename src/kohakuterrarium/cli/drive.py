"""``kt drive`` — non-interactive Drive record automation (design §12.5).

Operator automation over a saved session: resume it through the managed
:class:`~kohakuterrarium.studio.studio.Studio` surface (which resolves the node's
Drive settings), run one record operation through the
:mod:`kohakuterrarium.terrarium.drive.service.calls` façade, print a stable table or
``--json`` (the service DTO shape), then shut the engine down.

Mutations that omit ``--revision`` fail with a refetch instruction rather than
silently overwriting. Exit codes are meaningful: 0 ok, 1 error, 2 usage,
3 conflict, 4 not-found, 5 permission — so a script can branch on the outcome.
"""

import argparse
import asyncio
import json
from typing import Any

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.cli.asking import tell
from kohakuterrarium.cli.session_file import resolve_session
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.cli.words.layout import facts, table
from kohakuterrarium.studio.studio import Studio
from kohakuterrarium.terrarium.drive.errors import (
    DriveConflictError,
    DriveError,
    DriveIdempotencyConflictError,
    DriveNotFoundError,
    DrivePermissionError,
)
from kohakuterrarium.terrarium.drive.models import ActorRef
from kohakuterrarium.terrarium.drive.service import calls as _drives
from kohakuterrarium.terrarium.drive.standing import standing_text, stop_text
from kohakuterrarium.terrarium.drive.words import last_change
from kohakuterrarium.utils.wording.language import system_language

# Local operator console: the CLI acts as the trusted node operator.
_ACTOR = ActorRef("user", "local")

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_CONFLICT = 3
EXIT_NOT_FOUND = 4
EXIT_PERMISSION = 5


def drive_cli(args: argparse.Namespace) -> int:
    """Dispatch a ``kt drive`` subcommand (sync entry over the async body)."""
    sub = getattr(args, "drive_command", None)
    if sub is None:
        usage = (
            "kt drive --session <id> {list|show|create|assign|transition|"
            "deliveries|replay}"
        )
        tell(say("Usage: {usage}", usage=usage))
        return EXIT_USAGE
    return asyncio.run(_run(args, sub))


async def _run(args: argparse.Namespace, sub: str) -> int:
    """Resume the target session and execute one Drive operation."""
    path = resolve_session(args.session)
    if path is None:
        unknown = "No session fits '{query}'. All of them: {command}"
        tell(say(unknown, query=args.session, command="kt resume"))
        return EXIT_NOT_FOUND
    studio = await Studio.resume(path)
    try:
        return await _dispatch(sub, args, studio.service)
    except DriveError as exc:
        tell(_error_text(exc))
        return _exit_for(exc)
    finally:
        await studio.shutdown()


async def _resolve_graph(service: Any, requested: str | None) -> str:
    """The graph a graph-scoped op targets: the requested one, or the sole graph.

    A multi-graph session with no ``--graph`` is ambiguous and fails closed —
    never a silent ``creatures[0].graph_id`` pick.
    """
    ids = [g.graph_id for g in await service.list_graphs()]
    if requested:
        if requested not in ids:
            names = ", ".join(ids) or say("none")
            unknown = "There is no graph {name}. There are: {names}"
            raise DriveError(say(unknown, name=requested, names=names))
        return requested
    if not ids:
        raise DriveError(say("This session has no graph."))
    if len(ids) > 1:
        several = (
            "There are {count} Drive graphs in this session; choose one with --graph: "
            "{names}"
        )
        raise DriveError(say(several, count=len(ids), names=", ".join(ids)))
    return ids[0]


async def _creature_graph(service: Any, creature_id: str) -> str:
    """The graph a creature belongs to (for creature scope + assignment target)."""
    info = await service.get_creature_info(creature_id)
    if info is None:
        missing = "There is no creature {name} in this session."
        raise DriveError(say(missing, name=creature_id))
    return info.graph_id


async def _dispatch(sub: str, args: argparse.Namespace, service: Any) -> int:
    """Dispatch a Drive subcommand against the resumed service."""
    match sub:
        case "list":
            return await _list(args, service)
        case "show":
            return await _show(args, service)
        case "create":
            return await _create(args, service)
        case "assign":
            return await _assign(args, service)
        case "transition":
            return await _transition(args, service)
        case "deliveries":
            return await _deliveries(args, service)
        case "replay":
            return await _replay(args, service)
    tell(say("There is no command '{name}' here.", name=sub))
    return EXIT_USAGE


async def _list(args: argparse.Namespace, service: Any) -> int:
    """List Drive records across all graphs or one requested graph."""
    graph_id = await _resolve_graph(service, args.graph) if args.graph else None
    rows = await _drives.list_records(
        service,
        graph_id=graph_id,
        actor=_ACTOR,
        is_privileged=True,
        statuses=args.status,
        kinds=args.kind,
        mine=args.mine,
    )
    if args.json:
        print(json.dumps({"drives": rows}, indent=2, default=str))
    elif not rows:
        print(say("There is no Drive in this session."))
    else:
        _print_rows(rows)
    return EXIT_OK


async def _show(args: argparse.Namespace, service: Any) -> int:
    """Display one Drive record by id."""
    record = await _drives.get_record(
        service, args.drive_id, actor=_ACTOR, is_privileged=True
    )
    if record is None:
        tell(say("There is no Drive {name}.", name=args.drive_id))
        return EXIT_NOT_FOUND
    _emit(record, args.json)
    return EXIT_OK


async def _create(args: argparse.Namespace, service: Any) -> int:
    """Create a graph- or creature-scoped Drive record."""
    body: dict[str, Any] = {
        "kind": args.kind,
        "title": args.title,
        "scope_type": args.scope,
        "priority": args.priority,
    }
    # Creature scope targets the creature's own graph and records its id;
    # graph scope selects a graph (explicit, or the session's sole graph).
    if args.scope == "creature":
        if not args.creature:
            tell(say("{flag} is needed.", flag="--creature"))
            return EXIT_USAGE
        body["scope_id"] = args.creature
        graph_id = await _creature_graph(service, args.creature)
    else:
        graph_id = await _resolve_graph(service, args.graph)
    if args.spec_json:
        try:
            body["spec"] = json.loads(args.spec_json)
        except json.JSONDecodeError as exc:
            tell(f"--spec-json: {say('This is not valid JSON: {reason}', reason=exc)}")
            return EXIT_USAGE
    record = await _drives.create_record(
        service,
        graph_id=graph_id,
        actor=_ACTOR,
        body=body,
        is_privileged=True,
        operator=True,
    )
    _emit(record, args.json)
    return EXIT_OK


async def _assign(args: argparse.Namespace, service: Any) -> int:
    """Assign a Drive with optimistic revision checking."""
    if args.revision is None:
        tell(_needs_revision(args.drive_id))
        return EXIT_USAGE
    # The assignee's graph comes from the creature itself, not an arbitrary pick.
    assignee_graph_id = await _creature_graph(service, args.creature)
    record = await _drives.assign_record(
        service,
        args.drive_id,
        assignee_creature_id=args.creature,
        assignee_graph_id=assignee_graph_id,
        expected_revision=args.revision,
        actor=_ACTOR,
        is_privileged=True,
        operator=True,
    )
    _emit(record, args.json)
    return EXIT_OK


async def _transition(args: argparse.Namespace, service: Any) -> int:
    """Transition a Drive with optimistic revision checking."""
    if args.revision is None:
        tell(_needs_revision(args.drive_id))
        return EXIT_USAGE
    record = await _drives.transition_record(
        service,
        args.drive_id,
        target_status=args.status,
        expected_revision=args.revision,
        actor=_ACTOR,
        status_reason=args.reason,
        is_privileged=True,
    )
    _emit(record, args.json)
    return EXIT_OK


async def _deliveries(args: argparse.Namespace, service: Any) -> int:
    """List delivery history for a globally addressed Drive."""
    # Delivery lookup needs no graph binding, but still enforces actor privileges.
    deliveries = await _drives.list_deliveries_records(
        service, args.drive_id, actor=_ACTOR, is_privileged=True
    )
    if args.json:
        print(json.dumps({"deliveries": deliveries}, indent=2, default=str))
    elif not deliveries:
        print(say("There are no deliveries."))
    else:
        columns = ("delivery_id", "state", "reason", "attempt", "drive_revision")
        head = map(say, ("id", "state", "reason", "try", "revision"))
        rows = ([d[column] for column in columns] for d in deliveries)
        print("\n".join(table(head, rows)))
    return EXIT_OK


async def _replay(args: argparse.Namespace, service: Any) -> int:
    """Replay one dead-letter delivery."""
    delivery = await _drives.replay_delivery_record(
        service, args.delivery_id, actor=_ACTOR, is_privileged=True
    )
    _emit(delivery, args.json)
    return EXIT_OK


def _emit(record: dict[str, Any], as_json: bool) -> None:
    """Render a record as JSON or terminal detail rows."""
    if as_json:
        print(json.dumps(record, indent=2, default=str))
    else:
        _print_detail(record)


def _print_rows(rows: list[dict[str, Any]]) -> None:
    """Print the compact Drive table."""
    words = Say(system_language())
    lines = (
        (r["drive_id"], standing_text(r, words), r["revision"], r["kind"], r["title"])
        for r in rows
    )
    head = ("id", "state", "revision", "kind", "title")
    print("\n".join(table(map(say, head), lines)))


def _print_detail(record: dict[str, Any]) -> None:
    """Print selected fields from a Drive record."""
    words = Say(system_language())
    stopped = record.get("stopped")
    changed = record.get("status_change")
    # A delivery has a state and no status.
    state = words(str(record.get("state") or ""))
    if "status" in record:
        state = standing_text(record, words)
    rows = (
        ("id", record.get("drive_id")),
        ("title", record.get("title")),
        ("state", state),
        ("last change", changed and last_change(words, changed)),
        ("why", stopped and stop_text(stopped, words)),
        ("last result", stopped and stopped["last"]),
        ("revision", record.get("revision") or record.get("drive_revision")),
        ("kind", record.get("kind")),
        ("owner", record.get("owner")),
        ("done by", record.get("assignee_creature_id")),
        (("belongs to a {kind}", record.get("scope_type")), record.get("scope_id")),
        ("priority", str(record.get("priority", ""))),
        ("kept as", record.get("durability")),
        ("possible now", ", ".join(record.get("allowed_actions") or [])),
    )
    print("\n".join(facts((_named(name), value) for name, value in rows)))


def _named(name: str | tuple[str, Any]) -> str:
    return say(name) if isinstance(name, str) else say(name[0], kind=name[1])


def _needs_revision(drive_id: str) -> str:
    """Format guidance for a mutation missing its expected revision."""
    missing = "{flag} is needed. The revision now is shown by: {command}"
    show = f"kt drive --session <id> show {drive_id}"
    return say(missing, flag="--revision", command=show)


def _exit_for(exc: DriveError) -> int:
    """Map Drive errors to stable CLI exit codes."""
    if isinstance(exc, (DriveConflictError, DriveIdempotencyConflictError)):
        return EXIT_CONFLICT
    if isinstance(exc, DriveNotFoundError):
        return EXIT_NOT_FOUND
    if isinstance(exc, DrivePermissionError):
        return EXIT_PERMISSION
    return EXIT_ERROR


def _error_text(exc: DriveError) -> str:
    """Format a Drive error with actionable retry guidance."""
    match exc:
        case DriveConflictError() | DriveIdempotencyConflictError():
            text = "It was changed meanwhile: {reason}. Look at it again, then repeat this."
        case DrivePermissionError():
            text = "This is not allowed: {reason}"
        case DriveNotFoundError():
            text = "Not found: {reason}"
        case _:
            return say("Error: {error}", error=reason(exc))
    return say(text, reason=reason(exc))


__all__ = ["drive_cli"]
