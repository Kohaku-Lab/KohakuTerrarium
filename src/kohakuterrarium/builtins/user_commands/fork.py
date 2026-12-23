"""Fork the current session into a resumable file at a selected event."""

import uuid
from pathlib import Path

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)
from kohakuterrarium.session.migrations import path_for_version, FORMAT_VERSION
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def _parse_args(args: str) -> tuple[int | None, str | None]:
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
    """Build a sibling session path using the current format-version suffix."""
    parent = Path(parent_path)
    # Version suffixes must be removed before the fork name and current suffix apply.
    stem = parent.name
    for sep in (".v",):
        if sep in stem:
            stem = stem.split(sep)[0] + ".kohakutr"
            break
    base_dir = parent.parent
    fork_name = name or f"fork-{uuid.uuid4().hex[:8]}"
    base = stem.replace(".kohakutr", f"-{fork_name}.kohakutr")
    return path_for_version(str(base_dir / base), FORMAT_VERSION)


def _latest_event_id(store, agent_name: str) -> int:
    """Return the highest event ID recorded for ``agent_name``, or 0."""
    return max(
        (
            e.get("event_id", 0)
            for e in store.get_events(agent_name)
            if isinstance(e.get("event_id"), int)
        ),
        default=0,
    )


def _fork_to_file(store, target_path: str, event_id: int, name: str | None) -> str:
    """Fork ``store`` at ``event_id``, close the child, and return its path."""
    child = store.fork(target_path, at_event_id=event_id, name=name)
    try:
        return child.path
    finally:
        child.close(update_status=False)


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
            return UserCommandResult(error=say("No agent / session store in context."))
        event_id, name = _parse_args(args)
        store = agent.session_store
        if event_id is None:
            event_id = await store.run(_latest_event_id, store, agent.config.name)
            if event_id <= 0:
                return UserCommandResult(error=say("No events to fork from."))
        target_path = _suggest_target_path(store.path, name)
        try:
            child_path = await store.run(
                _fork_to_file, store, target_path, event_id, name
            )
        except Exception as e:
            logger.warning("Fork failed", error=str(e), exc_info=True)
            return UserCommandResult(error=say("Fork failed: {error}", error=e))
        return UserCommandResult(
            output=say(
                "Forked at event {event} → {path}\nResume with: kt resume {path}",
                event=event_id,
                path=child_path,
            )
        )
