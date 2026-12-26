"""A store, and a creature small enough to restore a session into."""

import pytest

from kohakuterrarium.core.agent.workspace import WorkspaceController
from kohakuterrarium.core.compact.manager import CompactConfig
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.scratchpad import Scratchpad
from kohakuterrarium.core.trigger_manager import TriggerManager
from kohakuterrarium.session.store import SessionStore


@pytest.fixture
def store(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    yield store
    store.close(update_status=False)


class _Named:
    """Anything of a creature that carries its settings."""

    def __init__(self, **values):
        self.__dict__.update(values)


class BareCreature:
    """What ``inject_saved_state`` needs of an agent, without a model or a loop."""

    def __init__(self, compact=None, elide=False):
        self.config = _Named(name="built")
        self.controller = _Named(
            conversation=Conversation(), config=_Named(elide_tool_results=elide)
        )
        self.session = _Named(scratchpad=Scratchpad())
        self.compact_manager = compact or _Named(config=CompactConfig())
        self.native_tool_options = None
        self.tool_options = None
        self.workspace = WorkspaceController(self)
        self.trigger_manager = TriggerManager(self._hear)

    async def _hear(self, event):
        pass

    def refresh_system_prompt(self):
        pass

    @property
    def messages(self) -> list[dict]:
        """The conversation without its system message."""
        said = self.controller.conversation.to_messages(include_metadata=True)
        return [m for m in said if m["role"] != "system"]

    @property
    def shown(self) -> list:
        return [m["content"] for m in self.messages]

    @property
    def at(self) -> tuple:
        """The turn, its branch, and the branches above it."""
        return self._turn_index, self._branch_id, self._parent_branch_path


@pytest.fixture
def bare_creature():
    return BareCreature
