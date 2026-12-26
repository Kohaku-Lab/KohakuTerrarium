"""Whether the server of ``kt app`` goes on when its window is gone, and who joins it."""

import asyncio
import time
from pathlib import Path
from typing import Any

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.llm.scripted_model import scripted_models
from kohakuterrarium.serving.desktop.shell_process import ShellProcess
from kohakuterrarium.serving.desktop.stay.record import (
    CLOSED,
    JOINED,
    READY,
    SHUTDOWN,
    WAITING,
    describe_server,
    running_code,
    write_record,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.atomic import remove_file
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

sessions_at_work = deferred("kohakuterrarium.api.at_work:sessions_at_work")

LOOK_SECONDS = 5.0
ANSWER_SECONDS = 10.0


class StayingServer:
    """Decides, at every look at the record, whether the server has to end."""

    def __init__(self, app: Any, path: Path, port: int, window: ShellProcess) -> None:
        self._state = app.state
        self._path = path
        self._about = describe_server(port)
        self._window: ShellProcess | None = window
        self._next_look = 0.0
        write_record(path, {**self._about, "status": READY})
        # The window loads meanwhile; only the next one has to know this.
        self._about |= {"code": running_code(), "scripted": scripted_models()}

    def has_to_end(self, record: dict[str, Any]) -> bool:
        """Take the turn that ``record`` gives; whether the server is needed no more."""
        status = record.get("status")
        if status == SHUTDOWN:
            return True
        if self._window is None:
            if status == JOINED:
                self._let_in(record)
                return False
            return not self._is_needed()
        if status != CLOSED and not self._window.has_ended():
            return False
        if not self._gem_lives():
            if status != CLOSED:
                run_state.leave_alone()
            return True
        self._wait_for_window()
        return False

    def end(self) -> None:
        """Leave no record of a server that has ended."""
        remove_file(self._path)

    def _wait_for_window(self) -> None:
        logger.info("The window closed; a Gems lives here, so the server goes on")
        self._window = None
        self._state.launch_gate.shut()
        write_record(self._path, {**self._about, "status": WAITING})

    def _let_in(self, record: dict[str, Any]) -> None:
        self._window = ShellProcess(record["window"], record.get("window_process"))
        token = self._state.launch_gate.new_token()
        write_record(self._path, {**self._about, "status": READY, "token": token})
        logger.info("A window opened the server again")

    def _gem_lives(self) -> bool:
        return self._state.gem_keeper.may_have_any()

    def _is_needed(self) -> bool:
        """Whether a Gem lives or a session still works; asked every few seconds."""
        if time.monotonic() < self._next_look:
            return True
        needed = self._gem_lives() or self._works()
        self._next_look = time.monotonic() + LOOK_SECONDS
        return needed

    def _works(self) -> bool:
        asked = asyncio.run_coroutine_threadsafe(
            sessions_at_work(self._state), self._state.scopes.loop
        )
        try:
            return asked.result(ANSWER_SECONDS)
        except Exception as exc:  # noqa: BLE001 - without an answer it goes on
            asked.cancel()
            logger.warning("Cannot tell whether a session works", error=repr(exc))
            return True


__all__ = ["StayingServer"]
