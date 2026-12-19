"""List or switch the live response branch within the current session."""

import asyncio

from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)
from kohakuterrarium.session.history.replay import (
    collect_branch_metadata,
    collect_user_groups,
    dedupe_adjacent_duplicate_events,
    replay_conversation,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def _format_listing(meta: dict[int, dict], user_groups: dict[int, dict]) -> str:
    """Format turns with alternatives, distinguishing edits from regenerations."""
    if not meta:
        return "No branches recorded yet."
    lines: list[str] = []
    has_any = False
    for ti in sorted(meta.keys()):
        info = meta[ti]
        groups = (user_groups.get(ti) or {}).get("groups") or []
        edit_count = len(groups)
        regen_max = max((len(g["branches"]) for g in groups), default=0)
        if edit_count <= 1 and regen_max <= 1:
            continue
        has_any = True
        if edit_count > 1:
            for gi, group in enumerate(groups, start=1):
                preview = (group["content"] or "").replace("\n", " ")[:40]
                lines.append(
                    f"  turn {ti} edit {gi}/{edit_count}: branches "
                    f"{group['branches']} — {preview!r}"
                )
        else:
            branches = info["branches"]
            lines.append(
                f"  turn {ti} regen 1..{len(branches)}: branches {branches} "
                f"(latest: {info['latest_branch']})"
            )
    if not has_any:
        return "No multi-branch turns yet — every turn has a single live response."
    return (
        "Turns with alternatives:\n"
        + "\n".join(lines)
        + ("\n\nUse '/branch <turn> <branch_id>' to switch.")
    )


@register_user_command("branch")
class BranchCommand(BaseUserCommand):
    name = "branch"
    aliases = ["br"]
    description = "List or switch the live branch of a turn (regen / edit alternatives)"
    layer = CommandLayer.AGENT

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        agent = context.agent
        if not agent or agent.session_store is None:
            return UserCommandResult(error="No agent / session store in context.")
        store = agent.session_store
        events, meta, user_groups = await store.run(
            _load_branch_history, store, agent.config.name
        )

        tokens = (args or "").split()
        if not tokens:
            return UserCommandResult(output=_format_listing(meta, user_groups))

        if tokens[0] == "latest":
            # An empty branch view makes replay select each turn's latest branch.
            conversation, count = await asyncio.to_thread(
                _replay_conversation, events, None, _conversation_class(agent)
            )
            agent._branch_view = {}
            agent.controller.conversation = conversation
            return UserCommandResult(
                output=f"Switched every turn back to its latest branch ({count} messages)."
            )

        if len(tokens) < 2:
            return UserCommandResult(
                error="Usage: /branch <turn_index> <branch_id>  |  /branch latest  |  /branch"
            )
        try:
            turn_index = int(tokens[0])
            branch_id = int(tokens[1])
        except ValueError:
            return UserCommandResult(error="turn_index and branch_id must be integers.")

        info = meta.get(turn_index)
        if not info:
            return UserCommandResult(error=f"Turn {turn_index} has no recorded events.")
        if branch_id not in info["branches"]:
            return UserCommandResult(
                error=(
                    f"Turn {turn_index} has no branch {branch_id}. "
                    f"Available: {info['branches']}"
                )
            )

        # The persisted view and rebuilt conversation must agree so subsequent
        # turns use the selected history.
        view = dict(getattr(agent, "_branch_view", {}) or {})
        view[turn_index] = branch_id

        conversation, count = await asyncio.to_thread(
            _replay_conversation, events, view, _conversation_class(agent)
        )
        agent._branch_view = view
        agent.controller.conversation = conversation
        return UserCommandResult(
            output=(
                f"Switched turn {turn_index} → branch {branch_id} "
                f"({count} messages live)."
            )
        )


def _conversation_class(agent):
    return agent.controller.conversation.__class__


def _load_branch_history(store, agent_name: str) -> tuple[list[dict], dict, dict]:
    """Read an agent's events with their branch and user-edit summaries."""
    events = dedupe_adjacent_duplicate_events(store.get_events(agent_name))
    return events, collect_branch_metadata(events), collect_user_groups(events)


def _replay_conversation(events: list[dict], view: dict | None, conv_cls):
    """Rebuild the conversation selected by ``view`` and count its messages."""
    replayed = replay_conversation(events, branch_view=view, include_metadata=True)
    return _rebuild_conv(replayed, conv_cls), len(replayed)


def _rebuild_conv(messages: list[dict], conv_cls):
    """Rebuild a conversation instance from replayed message dictionaries."""
    conv = conv_cls()
    for msg in messages:
        kwargs = {}
        if msg.get("tool_calls"):
            kwargs["tool_calls"] = msg["tool_calls"]
        if msg.get("tool_call_id"):
            kwargs["tool_call_id"] = msg["tool_call_id"]
        if msg.get("name"):
            kwargs["name"] = msg["name"]
        if msg.get("metadata"):
            kwargs["metadata"] = msg["metadata"]
        conv.append(msg.get("role", "user"), msg.get("content", ""), **kwargs)
    return conv
