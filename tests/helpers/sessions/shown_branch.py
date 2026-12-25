"""Make a recorded branch the live history of an agent."""

from kohakuterrarium.session.conversation.message_history import (
    apply_prepared_branch_view,
    prepare_branch_view,
)


def show_branch(agent, view: dict[int, int]) -> None:
    """Install the history of ``view`` as the log and its checkpoints hold it."""
    apply_prepared_branch_view(agent, prepare_branch_view(agent, view))
