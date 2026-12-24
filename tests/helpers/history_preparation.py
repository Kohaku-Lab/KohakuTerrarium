"""Act on an agent while a worker thread prepares a change to its history."""

import asyncio
import functools
import threading

from kohakuterrarium.core.agent.history import messages

WAIT = 20.0


class Preparation:
    """Run ``meanwhile`` on the loop during each preparation on a worker."""

    def __init__(
        self, monkeypatch, meanwhile=None, step="prepare_raw_prefix_for_target"
    ) -> None:
        self.beside = 0
        self.in_place = 0
        self._prepare = getattr(messages, step)
        self._meanwhile = meanwhile
        self._loop = asyncio.get_running_loop()
        self._loop_thread = threading.get_ident()
        run = functools.wraps(self._prepare)(functools.partial(self._run))
        monkeypatch.setattr(messages, step, run)

    def _run(self, *args, **kwargs):
        if threading.get_ident() == self._loop_thread:
            self.in_place += 1
            return self._prepare(*args, **kwargs)
        self.beside += 1
        prepared = self._prepare(*args, **kwargs)
        if self._meanwhile is not None:
            asyncio.run_coroutine_threadsafe(
                self._meanwhile(self.beside), self._loop
            ).result(WAIT)
        return prepared


def no_log_read_on_the_loop(monkeypatch, store) -> None:
    """Fail any read of the whole log, or of its fields, on this thread."""
    loop_thread = threading.get_ident()

    def guard(name):
        read = getattr(store, name)

        def guarded(*args, **kwargs):
            assert threading.get_ident() != loop_thread, "the loop read the whole log"
            return read(*args, **kwargs)

        monkeypatch.setattr(store, name, guarded)

    guard("get_events")
    guard("get_event_fields")
