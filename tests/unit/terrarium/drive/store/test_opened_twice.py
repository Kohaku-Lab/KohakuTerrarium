"""A graph's Drives are opened by its manager and by a split at the same moment."""

import asyncio

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.drive.store.migration import drive_sidecar_path
from kohakuterrarium.terrarium.drive.store.store import open_session_drive_repository

ROUNDS = 5


async def test_a_new_file_that_is_being_made_is_not_put_aside(tmp_path):
    """The second opener took a half made file for the rest of a crash: on Windows the
    split failed, elsewhere the first one went on writing into the file put aside."""
    for round_number in range(ROUNDS):
        store = SessionStore(tmp_path / f"{round_number}.kohakutr")
        try:
            first = open_session_drive_repository(store)
            opening = asyncio.create_task(first.export_rows())
            await asyncio.sleep(0)
            second = await asyncio.to_thread(open_session_drive_repository, store)
            await asyncio.gather(opening, second.export_rows())
        finally:
            store.close()
        aside = tmp_path / f"{drive_sidecar_path(store.path)}.corrupt"
        assert not aside.exists()
