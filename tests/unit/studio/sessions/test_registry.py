"""What Studio knows of a session beside its engine."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.studio.sessions.handles import Session
from kohakuterrarium.studio.sessions.registry import (
    meta_for,
    release_stale_store,
    stores_for,
)
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.file.lock import FileLock


@pytest.mark.parametrize("folder, there", [(".", True), ("", True), ("gone", False)])
def test_a_session_says_when_its_folder_is_gone(tmp_path, folder, there):
    """The page then asks for another one."""
    session = Session("s", "s", pwd=folder and str(tmp_path / folder))
    assert session.to_dict()["pwd_exists"] is there


async def test_sessions_are_known_by_engine_and_not_by_process():
    """Each account has an engine, and each request may have a service of its own."""
    async with Terrarium() as mine, Terrarium() as another:
        host, other_host = [
            SimpleNamespace(connected_nodes=lambda: []) for _ in range(2)
        ]
        for runtime, sid in ((LocalTerrariumService(mine), "a"), (host, "far")):
            meta_for(runtime)[sid] = {"name": sid}
            stores_for(runtime)[sid] = object()
        for runtime, sids in (
            (mine, {"a"}),
            (LocalTerrariumService(mine), {"a"}),
            (LocalTerrariumService(another), set()),
            (host, {"far"}),
            (other_host, set()),
        ):
            assert meta_for(runtime).keys() == stores_for(runtime).keys() == sids
        stores_for(mine).clear()


async def test_a_store_that_no_engine_has_lets_go_of_its_file(tmp_path):
    """Also when it is asked for by the name the file had in an older format."""
    path = tmp_path / "s.kohakutr"
    saved = f"{path}-v{FORMAT_VERSION}"
    async with Terrarium() as engine:
        stores_for(engine)["sid"] = SessionStore(saved, writer_lock=True)
        release_stale_store(engine, tmp_path / "other.kohakutr")
        assert "sid" in stores_for(engine) and FileLock(f"{saved}.lock").is_taken()
        release_stale_store(engine, path)
        assert "sid" not in stores_for(engine)
        lock = FileLock(f"{saved}.lock")
        lock.acquire()
        lock.release()
