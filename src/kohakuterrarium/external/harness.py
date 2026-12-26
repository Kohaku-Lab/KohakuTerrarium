"""Subclass hooks of ``ExternalCreature`` and their wiring to start / stop / resume.

The harness opens after the agent starts and closes after it stops. With
``resume`` declared, ``harness_state()`` is saved in the session after every
turn and on stop, tagged with the turn and branch it is current to, and handed
to ``restore_harness`` before the first turn of a resumed session. A state from
a later turn or another branch (a fork cut earlier) is not restored, nor is one
from another machine. The user is told with the first turn that began anew, and
when the harness lost its conversation while it was open (``host.begins_anew``).

A copy of a session leaves the conversation of the harness to its original. With
``fork`` declared the harness makes a copy of it as well, cut where the session is;
without, it begins a new one and is given what was said before as text.
"""

import asyncio
from typing import Any, ClassVar

from kohakuterrarium.core.conversation.file_note import (
    FILE_NOTE,
    NEW_CONVERSATION,
    file_note_text,
)
from kohakuterrarium.errors import ExternalCreatureUnsupportedError
from kohakuterrarium.external.said import SAID, said_before
from kohakuterrarium.external.types import ExternalInput
from kohakuterrarium.external.unasked import (
    UNASKED_SUFFIX,
    Unasked,
    packed,
    unpacked,
)
from kohakuterrarium.laboratory.machine_id import machine_id
from kohakuterrarium.session.store.records.harness import (
    COPIED,
    HARNESS_STATE_SUFFIX,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class ExternalHarnessMixin:
    """Hook defaults plus harness open / restore / save / close."""

    interfaces: ClassVar[frozenset[str]]
    # Whether ``restore_harness`` can go on with a state saved on another machine.
    resumes_anywhere: ClassVar[bool] = False
    config: Any
    session_store: Any
    output_router: Any

    def _init_harness_state(self) -> None:
        self._harness_open = False
        self._harness_restore_pending = True
        self._harness_lock = asyncio.Lock()
        # What the user is told with the next turn, as the former state was not used.
        self._new_conversation: dict[str, Any] | None = None
        # Where the conversation of the harness stood after each turn, "<turn>:<branch>".
        self._harness_places: dict[str, str] = {}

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
        """Continue from a saved ``harness_state()`` (``resume``).

        Raise when that is not possible; the harness then goes on with a new
        conversation, and KT tells the user.
        """
        raise ExternalCreatureUnsupportedError("resume is not declared")

    def harness_place(self) -> str:
        """Where the conversation stands after the turn that ended last (``fork``).

        "" when the harness cannot say; no copy begins there then.
        """
        raise ExternalCreatureUnsupportedError("fork is not declared")

    async def fork_harness(self, state: dict[str, Any], place: str) -> None:
        """Go on with a copy of the conversation of ``state`` up to ``place`` (``fork``).

        The conversation itself stays as it is and goes on elsewhere. Raise when no such
        copy can be made; KT then gives a new conversation what was said before as text.
        """
        raise ExternalCreatureUnsupportedError("fork is not declared")

    async def set_model(self, model: str, options: dict[str, Any]) -> None:
        """Switch the harness to another model of its bound backend (``model``)."""
        raise ExternalCreatureUnsupportedError("model is not declared")

    async def system_prompt_changed(self, prompt: str) -> None:
        """``host.system_prompt()`` is another text from now on (``system_prompt``).

        Called before the first turn, after the harness compacted, for another model
        and after a long rest; other changes come in front of the next input.
        """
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
                await self._read_unasked()
                await self._restore_saved_harness()

    async def _restore_saved_harness(self) -> None:
        if not self.supports("resume"):
            self.renew_system_prompt()
            return
        self._new_conversation = None
        self._harness_places = {}
        record = await _on_store(
            self.session_store,
            _load_record,
            self.session_store,
            self._harness_state_key,
        )
        if record is not None and record.get(COPIED):
            await self._go_apart(record)
            return
        elsewhere = record is not None and await asyncio.to_thread(
            _is_from_elsewhere, record
        )
        usable = record is not None and _is_current(
            record, self._turn_index, self._branch_id
        )
        if usable and elsewhere:
            usable = self.resumes_anywhere
        if record is not None and not usable:
            self._begin_anew(elsewhere)
        if not usable:
            logger.info(
                "No restorable harness state; the harness starts fresh",
                creature=self.config.name,
            )
            self.renew_system_prompt()
            return
        self._harness_places = _places_of(record)
        try:
            await self.restore_harness(record["state"])
        except Exception as exc:
            self._begin_anew(elsewhere)
            logger.warning(
                "restore_harness() failed; the harness continues fresh",
                creature=self.config.name,
                error=str(exc),
            )

    async def _go_apart(self, record: dict) -> None:
        """Leave the conversation of ``record`` to the session that this one is a copy of."""
        done = [*self._parent_branch_path, (self._turn_index, self._branch_id)]
        if self._processing_task is not None:
            # The turn that runs is the first one the original does not have.
            done.pop()
        here = [f"{turn}:{branch}" for turn, branch in done]
        places = {key: at for key, at in _places_of(record).items() if key in here}
        elsewhere = await asyncio.to_thread(_is_from_elsewhere, record)
        can = self.supports("fork") and (self.resumes_anywhere or not elsewhere)
        if can and here and here[-1] in places:
            try:
                await self.fork_harness(record["state"], places[here[-1]])
            except Exception as exc:
                logger.warning(
                    "The harness made no copy of its conversation; it is given the text",
                    creature=self.config.name,
                    error=str(exc),
                )
            else:
                self._harness_places = places
                await self._save_harness_state(turn_ended=False)
                return
        self._begin_with_text()

    def _begin_with_text(self) -> None:
        """Begin a new conversation of the harness with what was said in this one."""
        messages = self.controller.conversation.get_messages()
        if self._processing_task is not None:
            # The newest one is what the harness is asked now.
            messages = messages[:-1]
        said, cut = said_before(messages)
        if said:
            self.add_slip(said, source=SAID, key=SAID, any_branch=True)
        self.repeat_notes()
        if said:
            note = {"kind": NEW_CONVERSATION, "elsewhere": False, "told": True}
            self._new_conversation = {**note, "cut": cut}

    async def _keep_unasked(self, waiting: list[Unasked]) -> None:
        """Hold ``waiting``, also in the session, for the next turn that may begin."""
        before, self._unasked = self._unasked, waiting
        store, key = self.session_store, f"{self.config.name}:{UNASKED_SUFFIX}"
        if store is None or not (before or waiting):
            return
        try:
            await _on_store(store, _save_record, store, key, packed(waiting))
        except Exception as exc:
            logger.warning(
                "What waits for the harness was not saved",
                creature=self.config.name,
                error=str(exc),
            )

    async def _read_unasked(self) -> None:
        store, key = self.session_store, f"{self.config.name}:{UNASKED_SUFFIX}"
        rows = await _on_store(store, store.state.get, key)
        self._unasked = unpacked(rows) or self._unasked

    def _begin_anew(self, elsewhere: bool) -> None:
        """The harness knows nothing of before: tell the user, and it the notes again."""
        self.repeat_notes()
        self._harness_places = {}
        self._new_conversation = {"kind": NEW_CONVERSATION, "elsewhere": elsewhere}

    def conversation_lost(self) -> None:
        """Go on with a harness that begins a new conversation by itself; in a turn the
        user is told at once, else with the next one."""
        self._begin_anew(elsewhere=False)
        if self._external_turn_active:
            self.open_system_prompt()
            self._tell_new_conversation()

    def _tell_new_conversation(self) -> None:
        """Tell, once, that the harness does not know what was said before this turn."""
        note, self._new_conversation = self._new_conversation, None
        if note is not None:
            self.output_router.notify_activity(
                FILE_NOTE, file_note_text(note), metadata={"note": note}
            )

    async def _has_unread_state(self) -> bool:
        """Whether the session has a state and no turn came that would restore it."""
        if not self._harness_restore_pending:
            return False
        store, key = self.session_store, self._harness_state_key
        return await _on_store(store, _load_record, store, key) is not None

    async def _save_harness_state(self, turn_ended: bool = True) -> None:
        """Persist ``harness_state()`` with the turn, branch and machine it is of.

        A state that was not used, or not looked at yet, stays until a turn has begun.
        """
        store = self.session_store
        if store is None or not self.supports("resume") or not self._harness_open:
            return
        if self._new_conversation is not None or await self._has_unread_state():
            return
        try:
            state = self.harness_state()
            place = self.harness_place() if self.supports("fork") else ""
            if place and turn_ended:
                self._harness_places[f"{self._turn_index}:{self._branch_id}"] = place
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
            "machine": await asyncio.to_thread(machine_id),
            "places": dict(self._harness_places),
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


def _save_record(store: Any, key: str, record: dict | list) -> None:
    """Write a record of the harness (store thread)."""
    store.state[key] = record


def _load_record(store: Any, key: str) -> dict | None:
    """The saved record, or ``None`` when there is none with a state."""
    try:
        record = store.state.get(key)
    except Exception:
        return None
    if not isinstance(record, dict) or not isinstance(record.get("state"), dict):
        return None
    return record


def _places_of(record: dict) -> dict[str, str]:
    places = record.get("places")
    return dict(places) if isinstance(places, dict) else {}


def _is_current(record: dict, turn_index: int, branch_id: int) -> bool:
    """Whether a record is neither of a later turn nor of another branch of this one."""
    saved_turn = record.get("turn_index")
    if not isinstance(saved_turn, int) or saved_turn < turn_index:
        return True
    return saved_turn == turn_index and record.get("branch_id") in (None, branch_id)


def _is_from_elsewhere(record: dict) -> bool:
    """Whether a record names another machine than this one (requires blocking)."""
    saved = record.get("machine")
    here = machine_id() if saved else ""
    return bool(here) and saved != here
