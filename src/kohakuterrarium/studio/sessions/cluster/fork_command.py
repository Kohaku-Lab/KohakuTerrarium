"""``/fork`` typed at a creature whose team is on several machines."""

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.user_commands.fork import forked_answer, parse_fork
from kohakuterrarium.errors import error_text
from kohakuterrarium.studio.persistence.live import (
    SessionNotLiveError,
    ask_live,
    files_node,
)
from kohakuterrarium.studio.persistence.teams.teams import Part, had_team
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.sessions.cluster.fork_team import fork_team
from kohakuterrarium.terrarium.multi_node.routing import creature_graph_id
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


async def fork_by_command(
    service: Any,
    parts: Sequence[Part],
    creature_id: str,
    args: str,
    *,
    find: Callable[[str], Path | None],
    language: str,
    typed: str,
) -> dict[str, Any]:
    """Fork the whole team of a creature; the answer of the command.

    ``args`` may name an event of the creature's own session as the place, else it is
    the team as it is now.
    """
    say = Say(language)
    event_id, name = parse_fork(args)
    output, error = "", None
    try:
        asked = await _part_of(service, creature_id, parts)
        forked = await fork_team(
            service,
            parts,
            asked,
            at_event_id=event_id,
            as_now=event_id is None,
            name=name,
            find=find,
        )
        missing = [*forked["missing"], *forked["machines_missing"]]
        output = forked_answer(say, forked["fork_point"], forked["path"], missing)
    except Exception as exc:  # noqa: BLE001 - it is the answer to who typed it
        logger.warning("Fork failed", error=error_text(exc), exc_info=True)
        error = say("Fork failed: {error}", error=error_text(exc))
    answer = {
        "command": "fork",
        "output": output,
        "error": error,
        "success": error is None,
    }
    if typed and (kept := await _keep(service, creature_id, typed, output, error)):
        answer["answer_id"] = kept
    return answer


async def _part_of(service: Any, creature_id: str, parts: Sequence[Part]) -> str:
    """The name of the part that a running creature is in."""
    if (graph_id := await creature_graph_id(service, creature_id)) is None:
        raise LookupError(f"{creature_id!r} does not run")
    names = {part.name for part in parts}
    try:
        path = Path((await ask_live(service, "sessions.team", graph_id))["path"])
    except SessionNotLiveError:
        path = service.mirror.path_of(graph_id)
    own = normalize_session_stem(path)
    if own not in names:
        raise LookupError(f"No session of {creature_id!r} is here")
    return own


async def _keep(
    service: Any, creature_id: str, line: str, output: str, error: str | None
) -> str:
    """Have the answer stay in the conversation; empty where that cannot be done."""
    told = {
        "creature_id": creature_id,
        "line": line,
        "output": output,
        "error": error,
    }
    try:
        return await service.node_call(
            "creatures.keep_answer", told, creature=creature_id
        )
    except Exception as exc:  # noqa: BLE001 - an older worker does not know it
        logger.info("the answer of a command is not kept", error=error_text(exc))
        return ""


def is_on_machines(service: Any, parts: Sequence[Part], args: str) -> bool:
    """Whether the place that ``args`` name may need more than one session (blocking)."""
    if files_node(service) is None:
        return False
    if len(parts) > 1:
        return True
    return parse_fork(args)[0] is not None and any(
        had_team(part.path) for part in parts if part.path is not None
    )


__all__ = ["fork_by_command", "is_on_machines"]
