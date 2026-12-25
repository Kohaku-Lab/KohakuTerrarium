"""A creature that shares the notes of a team, without an engine."""

from typing import Any

from kohakuterrarium.core.environment import Environment
from kohakuterrarium.core.memory.store import Notes
from kohakuterrarium.core.memory.team.board import TeamHost
from kohakuterrarium.core.memory.team.notes import TeamNotes


def join_team(agent: Any, notes: Notes, *others: Any) -> TeamNotes:
    """Give ``agent`` team notes in a graph with ``others``."""

    def quiet(*_: Any) -> None:
        return None

    agent.environment = Environment()
    agent.team_notes = TeamNotes(
        agent, notes, changed=quiet, noticed=quiet, name_of=lambda one: one.config.name
    )
    agent.environment.team_notes.host = TeamHost(
        agents=lambda: [agent, *others], linked=lambda: False, changed=lambda: None
    )
    return agent.team_notes


__all__ = ["join_team"]
