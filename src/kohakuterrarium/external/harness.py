"""Subclass hooks of ``ExternalCreature`` and their wiring to start / stop / resume.

The harness opens after the agent starts and closes after it stops. With
``resume`` declared, ``harness_state()`` is saved in the session after every
turn and on stop, tagged with the turn and branch it is current to, and handed
to ``restore_harness`` before the first turn of a resumed session. A state from
a later turn or another branch (a fork cut earlier) is not restored.
"""

import asyncio
from typing import Any, ClassVar

from kohakuterrarium.errors import ExternalCreatureUnsupportedError
from kohakuterrarium.external.types import ExternalInput
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

HARNESS_STATE_SUFFIX = "external_harness"


class ExternalHarnessMixin:
    """Hook defaults plus harness open / restore / save / close."""

    interfaces: ClassVar[frozenset[str]]
    config: Any
    session_store: Any
    output_router: Any

    def _init_harness_state(self) -> None:
        self._harness_open = False
        self._harness_restore_pending = True
        self._harness_lock = asyncio.Lock()

    async def open_harness(self) -> None:
        """Start the harness (process, connection, session); called after start."""
        return None

    async def close_harness(self) -> None:
        """Release the harness; called after the agent stops."""
        return None

    async def run_turn(self, inputs: list[ExternalInput]) -> None:
        """Drive one harness turn for ``inputs``; report it through ``self.host``."""
        raise NotImplementedError(f"{type(self).__name__} must implement run_turn()")

    async def steer(self, inputs: list[ExternalInput]) -> None:
        """Deliver input that arrived while a turn runs (``steer``)."""
        raise ExternalCreatureUnsupportedError("steer is not declared")

    async def interrupt_turn(self) -> None:
        """Ask the running harness turn to stop early (``interrupt``)."""
        raise ExternalCreatureUnsupportedError("interrupt is not declared")

    def harness_state(self) -> dict[str, Any]:
        """JSON-safe state that lets the harness continue later (``resume``)."""
        raise ExternalCreatureUnsupportedError("resume is not declared")

    async def restore_harness(self, state: dict[str, Any]) -> None:
        """Continue from a saved ``harness_state()`` (``resume``)."""
        raise ExternalCreatureUnsupportedError("resume is not declared")

    async def set_model(self, model: str, options: dict[str, Any]) -> None:
        """Switch the harness to another model of its bound backend (``model``)."""
        raise ExternalCreatureUnsupportedError("model is not declared")

    async def system_prompt_changed(self, prompt: str) -> None:
        """The prompt from ``host.system_prompt()`` changed (``system_prompt``)."""
        return None

    def supports(self, interface: str) -> bool:
        """Whether this creature declares ``interface``."""
        return interface in self.interfaces

    @property
    def _harness_state_key(self) -> str:
        return f"{self.config.name}:{HARNESS_STATE_SUFFIX}"

    async def start(self) -> None:
        await super().start()
        try:
            await self._ensure_harness_ready()
        except Exception as exc:
            logger.warning(
                "External harness did not open at start; retrying on the first turn",
                creature=self.config.name,
                error=str(exc),
            )

    async def _ensure_harness_ready(self) -> None:
        """Open the harness once, then restore saved state once a store is attached."""
        async with self._harness_lock:
            if not self._harness_open:
                await self.open_harness()
                self._harness_open = True
            if self._harness_restore_pending and self.session_store is not None:
                self._harness_restore_pending = False
                await self._restore_saved_harness()

    async def _restore_saved_harness(self) -> None:
        if not self.supports("resume"):
            return
        state = await _on_store(
            self.session_store,
            _load_record,
            self.session_store,
            self._harness_state_key,
            self._turn_index,
            self._branch_id,
        )
        if state is None:
            logger.info(
                "No restorable harness state; the harness starts fresh",
                creature=self.config.name,
            )
            return
        try:
            await self.restore_harness(state)
        except Exception as exc:
            logger.warning(
                "restore_harness() failed; the harness continues fresh",
                creature=self.config.name,
                error=str(exc),
            )

    async def _save_harness_state(self) -> None:
        """Persist ``harness_state()`` with the turn and branch it is current to."""
        store = self.session_store
        if store is None or not self.supports("resume") or not self._harness_open:
            return
        try:
            state = self.harness_state()
        except Exception as exc:
            logger.warning(
                "harness_state() failed; not saved",
                creature=self.config.name,
                error=str(exc),
            )
            return
        record = {
            "state": state,
            "turn_index": self._turn_index,
            "branch_id": self._branch_id,
        }
        try:
            await _on_store(store, _save_record, store, self._harness_state_key, record)
        except Exception as exc:
            logger.warning(
                "Harness state was not saved",
                creature=self.config.name,
                error=str(exc),
            )

    async def _stop_inner(self, state: Any) -> None:
        await super()._stop_inner(state)
        await self._run_stage(state, "harness_close", self._shutdown_harness())

    async def _shutdown_harness(self) -> None:
        async with self._harness_lock:
            if not self._harness_open:
                return
            try:
                await self._save_harness_state()
            finally:
                self._harness_open = False
                self._harness_restore_pending = True
            try:
                await self.close_harness()
            except Exception as exc:
                logger.warning(
                    "close_harness() failed", creature=self.config.name, error=str(exc)
                )


async def _on_store(store: Any, fn: Any, *args: Any) -> Any:
    """Run ``fn`` on the store's affinity thread when it has one."""
    run = getattr(store, "run", None)
    if callable(run):
        return await run(fn, *args)
    return fn(*args)


def _save_record(store: Any, key: str, record: dict) -> None:
    """Write the harness state record (store thread)."""
    store.state[key] = record


def _load_record(store: Any, key: str, turn_index: int, branch_id: int) -> dict | None:
    """The saved state, or ``None`` when absent or from a later turn / other branch."""
    try:
        record = store.state.get(key)
    except Exception:
        return None
    if not isinstance(record, dict) or not isinstance(record.get("state"), dict):
        return None
    saved_turn = record.get("turn_index")
    if isinstance(saved_turn, int):
        if saved_turn > turn_index:
            return None
        if saved_turn == turn_index and record.get("branch_id") not in (
            None,
            branch_id,
        ):
            return None
    return record["state"]
