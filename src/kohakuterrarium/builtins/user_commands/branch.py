"""List or switch the live response branch within the current session."""

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)
from kohakuterrarium.session.conversation.chosen import selected_branch_view
from kohakuterrarium.session.history.replay import (
    collect_branch_metadata,
    collect_user_groups,
    dedupe_adjacent_duplicate_events,
)
from kohakuterrarium.session.readonly.live import read_beside


def _format_listing(
    say: Say, meta: dict[int, dict], user_groups: dict[int, dict]
) -> str:
    """Format turns with alternatives, distinguishing edits from regenerations."""
    if not meta:
        return say("No branches recorded yet.")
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
                    "  "
                    + say(
                        "turn {turn} edit {n}/{count}: branches {branches} — {preview!r}",
                        turn=ti,
                        n=gi,
                        count=edit_count,
                        branches=group["branches"],
                        preview=preview,
                    )
                )
        else:
            branches = info["branches"]
            lines.append(
                "  "
                + say(
                    "turn {turn} regen 1..{count}: branches {branches} (latest: {latest})",
                    turn=ti,
                    count=len(branches),
                    branches=branches,
                    latest=info["latest_branch"],
                )
            )
    if not has_any:
        return say("No multi-branch turns yet — every turn has a single live response.")
    return (
        say("Turns with alternatives:")
        + "\n"
        + "\n".join(lines)
        + "\n\n"
        + say("Use '/branch <turn> <branch_id>' to switch.")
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
        say = Say.to(context)
        agent = context.agent
        if not agent or agent.session_store is None:
            return UserCommandResult(
                error=say("There is no creature here, or no saved session.")
            )
        store = agent.session_store
        meta, user_groups, recorded = await read_beside(
            store, _load_branch_history, agent.config.name, selected_branch_view(agent)
        )

        tokens = (args or "").split()
        if not tokens:
            return UserCommandResult(output=_format_listing(say, meta, user_groups))

        if tokens[0] == "latest":
            count = await agent.select_branch()
            return UserCommandResult(
                output=say(
                    "Switched every turn back to its latest branch ({messages}).",
                    messages=say.messages(count),
                )
            )

        if len(tokens) < 2:
            return UserCommandResult(
                error=say.usage(
                    "/branch <turn_index> <branch_id>  |  /branch latest  |  /branch"
                )
            )
        try:
            turn_index = int(tokens[0])
            branch_id = int(tokens[1])
        except ValueError:
            return UserCommandResult(
                error=say("turn_index and branch_id must be integers.")
            )

        branches = recorded.get(turn_index)
        if not branches:
            return UserCommandResult(
                error=say("Turn {turn} has no recorded events.", turn=turn_index)
            )
        if branch_id not in branches:
            return UserCommandResult(
                error=say(
                    "Turn {turn} has no branch {branch}. Available: {branches}",
                    turn=turn_index,
                    branch=branch_id,
                    branches=sorted(branches),
                )
            )

        count = await agent.select_branch(turn_index, branch_id)
        return UserCommandResult(
            output=say(
                "Switched turn {turn} → branch {branch} ({messages} live).",
                turn=turn_index,
                branch=branch_id,
                messages=say.messages(count),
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
