"""Every action of ``kt_change``; each works on this computer and through the host."""

from kohakuterrarium.studio.manage.change import graph, sessions
from kohakuterrarium.studio.manage.change.subject import Action, Subject

ACTIONS: dict[str, Action] = {**sessions.ACTIONS, **graph.ACTIONS}

__all__ = ["ACTIONS", "Subject"]
