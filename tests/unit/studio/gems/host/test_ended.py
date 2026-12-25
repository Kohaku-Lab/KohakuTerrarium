"""``studio/node/ended.py``: what a process that ended is said to have been doing."""

import asyncio

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.studio.gems.host import session as gem_session
from kohakuterrarium.studio.node.ended import was_doing
from kohakuterrarium.studio.sessions.live import live_sessions, restore
from tests.helpers.managers.gem_life import HOUR
from tests.helpers.waiting import wait_until


async def test_the_log_names_what_was_brought_back_or_awake(
    life, ruby, tmp_path, monkeypatch
):
    where = life.host._reach.session_dir
    told = {}

    def looks_while(module):
        real = module.resume_session

        async def resume(*args, **kwargs):
            told[module.__name__] = was_doing(where, run_state.BOOT_ID)
            return await real(*args, **kwargs)

        monkeypatch.setattr(module, "resume_session", resume)

    assert was_doing(where, run_state.BOOT_ID) == []
    life.minds.hold = asyncio.Event()
    ruby.wake_now()
    await wait_until(lambda: life.minds.held)
    assert was_doing(where, run_state.BOOT_ID) == ["a wake of Ruby (Gems)"]
    # Another process that ended before had nothing to do with it.
    assert was_doing(where, "before") == []
    life.minds.release()
    await life.settled()

    looks_while(gem_session)
    await life.end()
    await life.begin()
    await life.pass_time(HOUR)
    assert told.pop(gem_session.__name__) == ["brought back Ruby (Gems)"]
    assert was_doing(where, run_state.BOOT_ID) == []

    looks_while(restore)
    file = life.ruby.gem.state.session_path
    row = {"session_id": "s", "session_dir": str(where), "boot_id": "before"}
    live_sessions().add(file, **row)
    await restore.restore_row(life.service, live_sessions().get(file))
    (said,) = told.values()
    assert said[0].startswith("brought back the session ")
    assert was_doing(where, run_state.BOOT_ID) == []
