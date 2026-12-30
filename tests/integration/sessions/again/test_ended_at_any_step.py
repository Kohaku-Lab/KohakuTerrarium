"""Sessions whose resume, or whose stop, is ended while it goes on."""

import asyncio
from pathlib import Path

from kohakuterrarium.session.store.lifecycle.brief import opened_briefly
from kohakuterrarium.studio.persistence.resume.one_at_a_time import one_end
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.registry import stores_for
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from tests.helpers.sessions.steps import Steps


def _write_to(path: Path) -> None:
    with opened_briefly(path) as store:
        store.meta["seen"] = True


async def test_the_file_is_free_whenever_a_resume_or_a_stop_is_ended(
    tmp_path, monkeypatch
):
    """ended at each step of the resume → written to at once → resumed, and the stop
    cancelled at each of its steps → written to at once, unless it goes on running."""
    config = tmp_path / "worker.yaml"
    config.write_text(
        "name: worker\ninput: {type: none}\noutput: {type: none}\n", encoding="utf-8"
    )
    engine = Terrarium(session_dir=str(tmp_path))
    service = LocalTerrariumService(engine)
    started = await lifecycle.start_creature(
        service, config_path=str(config), pwd=str(tmp_path)
    )
    name = started.session_id
    path = Path(stores_for(service)[name].path)
    await lifecycle.stop_session(service, name)
    steps = Steps(monkeypatch)

    def resume() -> asyncio.Task:
        return asyncio.create_task(resume_session(service, path))

    async def is_free() -> None:
        await asyncio.to_thread(_write_to, path)

    ended = 0
    while True:
        steps.begin(ended)
        coming = resume()
        if not await steps.is_held(coming):
            break
        # It is told to end before the step goes on.
        asyncio.get_running_loop().call_soon(steps.let_go)
        async with one_end(path, how="stopped"):
            if not engine.list_graphs():
                await is_free()
        await asyncio.gather(coming, return_exceptions=True)
        if engine.list_graphs():
            await lifecycle.stop_session(service, name)
        ended += 1
    assert ended and (await coming).session_id == name

    cancelled = 0
    while True:
        steps.begin(cancelled)
        stopping = asyncio.create_task(lifecycle.stop_session(service, name))
        if not await steps.is_held(stopping):
            break
        stopping.cancel()
        asyncio.get_running_loop().call_soon(steps.let_go)
        await asyncio.gather(stopping, return_exceptions=True)
        if not engine.list_graphs():
            await is_free()
            await resume()
        cancelled += 1
    assert cancelled
    await is_free()
    await engine.shutdown()
