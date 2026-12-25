"""An agent-shaped object whose outputs are recorded into a real session."""

from types import SimpleNamespace
from typing import Any

from kohakuterrarium.core.agent.slips import AgentSlipsMixin
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.session.output.output import SessionOutput
from kohakuterrarium.testing.output import OutputRecorder


class PageOutput(OutputRecorder):
    """A web-like output that draws ``kt.app`` and keeps the widget events it gets."""

    def __init__(self) -> None:
        super().__init__()
        self.widget_events: list[Any] = []

    def ui_renderers(self) -> dict[str, int]:
        return {"kt.app": 1}

    async def on_widget(self, event: Any) -> None:
        self.widget_events.append(event)


class RecordedAgent(AgentSlipsMixin):
    """Router, session output, conversation and branch position, without a model."""

    def __init__(self, store: Any, name: str = "alice") -> None:
        self.config = SimpleNamespace(name=name)
        self.session_store = store
        self._init_slips_state()
        self._prompt_addition = None
        self.compact_rounds = 0
        self.controller = SimpleNamespace(conversation=Conversation())
        self.page = PageOutput()
        self.output_router = OutputRouter(self.page)
        self.recorder = SessionOutput(name, store, self)
        self.output_router.add_secondary(self.recorder)
        self.at(1)

    def at(self, turn: int, branch: int = 1, path: tuple = ()) -> None:
        """Move to a turn and branch of the conversation."""
        self._turn_index = turn
        self._branch_id = branch
        self._parent_branch_path = list(path)
