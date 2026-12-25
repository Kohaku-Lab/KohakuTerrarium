"""A session file that somebody in this process is still opening."""

import asyncio
import threading
from contextlib import asynccontextmanager

from kohakuterrarium.session.errors import SessionNotReadyError
from kohakuterrarium.session.readonly import view
from kohakuterrarium.session.store import SessionStore, assembly


@asynccontextmanager
async def being_opened(path, monkeypatch, *, until_refused=False):
    """Have somebody open the session at ``path`` who is not done meanwhile.

    With ``until_refused`` that one is done as soon as a reader was told to wait.
    """
    opens, begun, go_on = assembly.open_point, threading.Event(), threading.Event()

    def slowly_once(store):
        if store.path == str(path) and not begun.is_set():
            begun.set()
            go_on.wait(60)
        return opens(store)

    class Refused(SessionNotReadyError):
        def __init__(self, *args):
            super().__init__(*args)
            go_on.set()

    with monkeypatch.context() as slow:
        slow.setattr(assembly, "open_point", slowly_once)
        if until_refused:
            slow.setattr(view, "SessionNotReadyError", Refused)
        opening = asyncio.create_task(
            asyncio.to_thread(SessionStore.open_readonly, path)
        )
        assert await asyncio.to_thread(begun.wait, 10)
        try:
            yield
        finally:
            go_on.set()
            (await opening).close(update_status=False)


__all__ = ["being_opened"]
