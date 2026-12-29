"""Fork the current session into a resumable file at a selected event."""

import uuid
from collections.abc import Sequence
from pathlib import Path

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)
from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.session.migrations import path_for_version, FORMAT_VERSION
from kohakuterrarium.session.store.lifecycle.open import copied_beside
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def parse_fork(args: str) -> tuple[int | None, str | None]:
    """Parse an optional event ID and session name for a fork operation."""
    tokens = (args or "").split()
    event_id: int | None = None
    name: str | None = None
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok == "--name" and i + 1 < len(tokens):
            name = tokens[i + 1]
            i += 2
            continue
        try:
            event_id = int(tok)
        except ValueError:
            pass
        i += 1
    return event_id, name


def _suggest_target_path(parent_path: str, name: str | None) -> str:
    """Build a sibling session path of the current format."""
    parent = Path(parent_path)
    fork_name = name or f"fork-{uuid.uuid4().hex[:8]}"
    child = f"{normalize_session_stem(parent)}-{fork_name}.kohakutr"
    return path_for_version(parent.with_name(child), FORMAT_VERSION)


def _fork_to_file(
    store, target_path: str, event_id: int | None, name: str | None
) -> dict:
    """Fork ``store`` at ``event_id``, or as it is now, and close the child."""
    place = {"at_event_id": event_id}
    if event_id is None:
        place = {"at_event_id": store.global_max_event_id, "moment": float("inf")}
        if place["at_event_id"] <= 0:
            return {}
    child = store.fork(target_path, name=name, **place)
    try:
        return {"path": child.path, **child.load_meta()["lineage"]["fork"]}
    finally:
        child.close(update_status=False)


async def _fork_beside(
    store, target_path: str, event_id: int | None, name: str | None
) -> dict:
    """Fork ``store`` while the other creatures of its session go on."""
    async with copied_beside(store) as source:
        return await source.run(_fork_to_file, source, target_path, event_id, name)


async def _fork_team(
    context: UserCommandContext, event_id: int | None, name: str | None
) -> dict | None:
    """The fork of a team that is on several machines, made by the host.

    None without a host, and when the session of the creature is the whole team.
    """
    host = getattr(context.extra.get("engine"), "_fork_link", None)
    creature_id = context.extra.get("creature_id")
    if host is None or not creature_id:
        return None
    return await host.fork(creature_id, event_id, name)


def forked_answer(say: Say, event_id: int, path: str, missing: Sequence[str]) -> str:
    """What the command answers; ``missing`` was in the team and is not in the fork."""
    said = say(
        "Forked at event {event} → {path}\nResume with: kt resume {path}",
        event=event_id,
        path=path,
    )
    if missing:
        names = ", ".join(missing)
        said += "\n" + say("Not in the fork: {names}. It says why.", names=names)
    return said


@register_user_command("fork")
class ForkCommand(BaseUserCommand):
    name = "fork"
    # ``branch`` must remain available for switching branches within one session.
    aliases: list[str] = []
    description = "Fork the current session into a new file"
    layer = CommandLayer.AGENT

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        agent = context.agent
        if not agent or agent.session_store is None:
            return UserCommandResult(
                error=say("There is no creature here, or no saved session.")
            )
        event_id, name = parse_fork(args)
        store = agent.session_store
        target_path = _suggest_target_path(store.path, name)
        try:
            fork = await _fork_team(context, event_id, name) or await _fork_beside(
                store, target_path, event_id, name
            )
        except Exception as e:
            logger.warning("Fork failed", error=str(e), exc_info=True)
            return UserCommandResult(error=say("Fork failed: {error}", error=e))
        if not fork:
            return UserCommandResult(error=say("No events to fork from."))
        missing = fork.get("missing") or []
        said = forked_answer(say, fork["fork_point"], fork["path"], missing)
        return UserCommandResult(output=said)
