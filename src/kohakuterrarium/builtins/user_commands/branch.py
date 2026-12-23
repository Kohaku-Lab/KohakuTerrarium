"""List or switch the live response branch within the current session."""

from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.core.conversation.continuation import selected_branch_view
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
)
from kohakuterrarium.utils.counted import counted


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
        meta, user_groups, recorded = await store.run(
            _load_branch_history, store, agent.config.name, selected_branch_view(agent)
        )

        tokens = (args or "").split()
        if not tokens:
            return UserCommandResult(output=_format_listing(meta, user_groups))

        if tokens[0] == "latest":
            count = await agent.select_branch()
            return UserCommandResult(
                output=f"Switched every turn back to its latest branch ({counted(count, 'message')})."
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

        branches = recorded.get(turn_index)
        if not branches:
            return UserCommandResult(error=f"Turn {turn_index} has no recorded events.")
        if branch_id not in branches:
            return UserCommandResult(
                error=(
                    f"Turn {turn_index} has no branch {branch_id}. "
                    f"Available: {sorted(branches)}"
                )
            )

        count = await agent.select_branch(turn_index, branch_id)
        return UserCommandResult(
            output=(
                f"Switched turn {turn_index} → branch {branch_id} "
                f"({counted(count, 'message')} live)."
            )
        )


def _load_branch_history(
    store, agent_name: str, view: dict[int, int]
) -> tuple[dict, dict, dict[int, set[int]]]:
    """Summarize branches and user edits under ``view``, and all recorded branches."""
    events = dedupe_adjacent_duplicate_events(store.get_events(agent_name))
    recorded: dict[int, set[int]] = {}
    for event in events:
        turn, branch = event.get("turn_index"), event.get("branch_id")
        if isinstance(turn, int) and isinstance(branch, int) and min(turn, branch) > 0:
            recorded.setdefault(turn, set()).add(branch)
    return (
        collect_branch_metadata(events, branch_view=view),
        collect_user_groups(events, branch_view=view),
        recorded,
    )
