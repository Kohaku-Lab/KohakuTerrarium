"""A session file that somebody in this process is still opening."""

import asyncio
import threading
from contextlib import asynccontextmanager

from kohakuterrarium.session.errors import SessionNotReadyError
from kohakuterrarium.session.readonly import view
from kohakuterrarium.session.store import SessionStore


@asynccontextmanager
async def being_opened(
    path, monkeypatch, *, until_refused=False, writes=False, until_asked=False
):
    """Have somebody open the session at ``path`` who is not done meanwhile.

    With ``until_refused`` that one is done as soon as a reader was told to wait. One
    that ``writes`` has no table open yet; with ``until_asked`` it is done as soon as a
    reader waits for it.
    """
    step = "_open_tables" if writes else "_restore_counters"
    restore, wait_opened = getattr(SessionStore, step), SessionStore.wait_opened
    begun, go_on = threading.Event(), threading.Event()

    def slowly_once(store):
        if store.path == str(path) and not begun.is_set():
            begun.set()
            go_on.wait(60)
        return restore(store)

    class Refused(SessionNotReadyError):
        def __init__(self, *args):
            super().__init__(*args)
            go_on.set()

    def asked(store, seconds):
        go_on.set()
        return wait_opened(store, 60)

    with monkeypatch.context() as slow:
        slow.setattr(SessionStore, step, slowly_once)
        if until_asked:
            slow.setattr(SessionStore, "wait_opened", asked)
        if until_refused:
            slow.setattr(view, "SessionNotReadyError", Refused)
        opening = asyncio.create_task(
            asyncio.to_thread(
                SessionStore if writes else SessionStore.open_readonly, path
            )
        )
        assert await asyncio.to_thread(begun.wait, 10)
        try:
            yield
        finally:
            go_on.set()
            (await opening).close(update_status=False)


__all__ = ["being_opened"]
