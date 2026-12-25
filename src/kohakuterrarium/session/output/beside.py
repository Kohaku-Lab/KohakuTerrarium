"""Record an agent that a plugin runs beside a creature, in the session of the creature."""

from collections.abc import Callable
from typing import Any

from kohakuterrarium.llm.cost import selector_of
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.session.output.output import SessionOutput
from kohakuterrarium.session.run_state import RunTracker


class BesideOutput(SessionOutput):
    """Records what the agent is shown, thinks, calls and answers, for whoever looks.

    Its turns are no use of the session, and nothing goes on from the record: there is no
    saved conversation, no run record and no state of it. ``about`` opens the record at
    the first turn, with the model and the system prompt; ``stopped`` hears of the end.
    """

    def __init__(
        self,
        agent: Any,
        store: Any,
        namespace: str,
        about: dict[str, Any],
        stopped: Callable[[], None],
    ) -> None:
        super().__init__(agent.config.name, store, agent, event_key_prefix=namespace)
        self._run = RunTracker(store, namespace, _leave_out)
        self._about: dict[str, Any] | None = about
        self._stopped = stopped

    async def stop(self) -> None:
        await super().stop()
        self._stopped()

    def _note_input(self, event: OutputEvent) -> None:
        about, self._about = self._about, None
        if about is not None:
            about["llm_name"] = selector_of(self._agent.llm)
            about["system_prompt"] = self._agent.get_system_prompt()
            self._record("agent_attached", about)
        self._record("user_message", {"content": event.content})

    def _handle_session_info(self, name: str, detail: str, metadata: dict) -> None:
        """What it runs on is in the event that opens the record."""

    def _note_use(self) -> None:
        """The creature uses the session, not who is beside it."""

    async def _save_turn(self) -> None:
        """Nothing goes on from here."""

    def _persist_token_totals(self, last_prompt: int) -> None:
        """The creature counts what was used."""

    def _write_hook_times(self, **_but: Any) -> None:
        self._hook_times.take()

    def save_scratchpad(self) -> None:
        """Nothing goes on from here."""

    def _watch_saving(self) -> None:
        """The recorder of the creature tells the user when nothing is saved."""

    def not_saved(self, error: Exception) -> None:
        """The recorder of the creature tells the user when nothing is saved."""


def _leave_out(*_write: Any, **_values: Any) -> None:
    """Take a write that is not wanted."""


__all__ = ["BesideOutput"]
