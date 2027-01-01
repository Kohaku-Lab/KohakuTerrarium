"""What a deletion takes along on every machine that has the session, and what it leaves.

A host and a worker over real WebSockets, driven through the routes of the server. With 0
days it goes at once, and so it does at the end of the days that it can come back.
"""

import asyncio
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.computer.desks import note_used
from kohakuterrarium.computer.places import known
from kohakuterrarium.computer.places.protocol import Desk
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.llm.media.stored import artifacts_folder
from kohakuterrarium.machines.answers.terrarium.files import TerrariumFilesAdapter
from kohakuterrarium.session.machines.holder import given_to
from kohakuterrarium.session.path_list import PathList
from kohakuterrarium.session.resume.staged import staged_path
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.session.mirror.files import SAVED_PATHS_FILE
from kohakuterrarium.session.sync import complete
from kohakuterrarium.studio.node.sessions import deleting as on_node
from kohakuterrarium.studio.persistence.deletion import (
    delete_saved,
    describe_deletion,
    waiting_copies,
)
from kohakuterrarium.studio.persistence.recently_deleted import days
from kohakuterrarium.studio.persistence.session_index import (
    close_session_index,
    get_session_index_default,
)
from kohakuterrarium.studio.persistence.session_index.refresh import reconcile_guarded
from kohakuterrarium.studio.persistence.store import delete_session_files
from kohakuterrarium.studio.sessions import deleting, lifecycle, rejoined
from kohakuterrarium.studio.sessions.deleting import delete_waiting_copies
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.terrarium import Terrarium
from tests.helpers.computer.fake_computer import FakePlace
from tests.helpers.machines.host_and_worker import host_and_worker
from tests.helpers.sessions.old_sessions import OLD_FORMAT
from tests.helpers.waiting import wait_until

PICTURE = "generated_images/cat.png"


@pytest.fixture(autouse=True)
def _at_once(monkeypatch):
    monkeypatch.setattr(days, "DEFAULT_DAYS", 0)
    yield
    close_session_index()


async def _session_with_picture(one) -> tuple[str, Path, Path]:
    """A running session of ``w1`` with a picture: its id, its file and its mirror."""
    started = await lifecycle.start_creature(
        one.service, config=AgentConfig(name="ann"), on_node="w1"
    )
    sid = started.session_id
    creature = one.engine.get_creature(started.creatures[0]["creature_id"])
    assert (await creature.run("hello", timeout=30)).ok
    store = creature.agent.session_store
    store.write_artifact(PICTURE, b"cat!")
    mirror = one.sessions / "mirror" / f"{sid}.kohakutr"
    await wait_until(lambda: _has_picture(mirror), what="the mirror")
    return sid, Path(store.path), mirror


async def _none(sessions) -> int:
    return 0


def _has_picture(session: Path) -> bool:
    return (artifacts_folder(session) / PICTURE).is_file()


@pytest.mark.parametrize("artifacts", [False, True])
async def test_the_file_of_the_worker_goes_and_its_pictures_only_with_the_tick(
    tmp_path, monkeypatch, scripted, artifacts
):
    async with host_and_worker(tmp_path, monkeypatch) as one:
        sid, there, mirror = await _session_with_picture(one)
        place = FakePlace()
        monkeypatch.setitem(known._PLACES, place.id, place)
        note_used(place.id)
        for desk in (Desk(sid, "ann"), Desk("another", "ann")):
            await place.open(desk)
        # one computer stands for both machines here, so only the worker's is counted
        monkeypatch.setattr(deleting, "count_desks", _none)
        about = (await one.http.get(f"/sessions/{sid}/deletion")).json()
        assert about == {
            "files": 1,
            "bytes": 4,
            "desks": 1,
            "shown_elsewhere": False,
            "pearls": 0,
            "joined": [],
            "node": "w1",
            "node_away": False,
            "days": 0,
            "frees": 0,
        }
        heirs = one.service._record.heirs
        heirs.add(("creator",), None, {sid})
        asked = {"artifacts": "true"} if artifacts else {}
        answer = await one.http.delete(f"/sessions/{sid}", params=asked)
        assert not heirs
        assert answer.status_code == 200, answer.text
        assert answer.json()["artifacts"] == ("deleted" if artifacts else "kept")
        assert (answer.json()["node"], answer.json()["node_waits"]) == ("w1", False)
        await asyncio.sleep(0.3)
        assert not there.exists() and not mirror.exists()
        assert _has_picture(there) is _has_picture(mirror) is (not artifacts)
        kept = {desk.session for desk in await place.desks()}
        assert kept == ({"another"} if artifacts else {"another", sid})
        assert not one.engine.list_graphs()
        assert waiting_copies(one.sessions) == []


@pytest.mark.parametrize("away", [False, True])
async def test_the_worker_no_longer_reads_what_it_deletes(
    tmp_path, monkeypatch, scripted, away
):
    """Neither the rest of a session that just stopped, nor what a restart left unsent."""
    async with host_and_worker(tmp_path, monkeypatch) as one:
        sid, there, _mirror = await _session_with_picture(one)
        reading, read, read_meanwhile = [], [], []
        real_open, real_delete = SessionStore.open_readonly, on_node._delete

        def slow_open(path):
            if Path(path) != there:
                return real_open(path)
            reading.append(path)
            read.append(path)
            try:
                time.sleep(0.5)
                return real_open(path)
            finally:
                reading.remove(path)

        def delete(files, artifacts):
            read_meanwhile.append(bool(reading))
            before = len(read)
            time.sleep(0.2)
            read_meanwhile.append(len(read) > before)
            return real_delete(files, artifacts)

        monkeypatch.setattr(SessionStore, "open_readonly", staticmethod(slow_open))
        monkeypatch.setattr(on_node, "_delete", delete)
        if away:
            await one.leave()
        answer = (await one.http.delete(f"/sessions/{sid}")).json()
        assert answer["node_waits"] is away
        if away:
            await one.come_back()
        await wait_until(lambda: one.engine._ended_session(sid) is None)
        assert read_meanwhile == [False, False]
        assert not there.exists()


async def test_nothing_holds_the_file_that_was_being_closed(
    tmp_path, monkeypatch, scripted
):
    """Fault: a deletion that came while the threads were busy took back the closing of
    the file, and Windows deletes no open file."""
    async with host_and_worker(tmp_path, monkeypatch) as one:
        sid, there, _mirror = await _session_with_picture(one)
        await lifecycle.stop_session(one.service, sid)
        await wait_until(lambda: one.engine._ended_session(sid) is None)
        loop, sent = asyncio.get_running_loop(), asyncio.Event()
        loop.set_default_executor(threads := ThreadPoolExecutor(1))
        answers, ask = [], complete.mirror_ends

        async def then_busy(*asked):
            answers.append(await ask(*asked))
            if len(answers) == 2:
                threads.submit(time.sleep, 0.3)
                sent.set()
            return answers[-1]

        monkeypatch.setattr(complete, "mirror_ends", then_busy)
        one.engine._send_added(sid, there)
        await asyncio.wait_for(sent.wait(), 20)
        asked = SimpleNamespace(engine=one.engine)
        await on_node.delete_saved(asked, session_ids=[sid])
        assert not there.exists()


async def test_a_team_goes_as_a_whole(tmp_path, monkeypatch, scripted):
    """The pictures of both parts stay while a session outside the team may show them."""
    async with host_and_worker(tmp_path, monkeypatch) as one:
        for fork in (True, False):
            sid, there, _mirror = await _session_with_picture(one)
            made = await lifecycle.start_creature(
                one.service, config=AgentConfig(name="bo"), on_node="_host"
            )
            ids = [made.creatures[0]["creature_id"]]
            ids += [c.creature_id for c in one.engine.list_creatures()]
            await one.service.connect(*ids, channel="plan")
            beside = one.node.engine.get_creature(ids[0])
            here = Path(beside.agent.session_store.path)
            team = sorted([here.stem, sid])
            await lifecycle.stop_session(one.service, made.session_id)
            if fork:
                store = SessionStore(str(here))
                store.fork(str(one.sessions / "fork.kohakutr"), at_event_id=1).close()
                store.close(update_status=False)
            for name in team:
                about = await one.http.get(f"/sessions/{name}/deletion?team=true")
                assert about.json()["files"] == 1, about.text
                assert about.json()["shown_elsewhere"] is fork
                assert about.json()["nodes_now"] == []
            await one.leave()
            about = (await one.http.get(f"/sessions/{sid}/deletion?team=true")).json()
            assert (about["node"], about["nodes_now"]) == ("w1", ["_host"])
            await one.come_back()
            asked = {"artifacts": "true", "team": "true"}
            answer = await one.http.delete(f"/sessions/{team[1]}", params=asked)
            assert answer.status_code == 200, answer.text
            assert not here.exists() and not there.exists()
            assert _has_picture(there) is fork


async def test_a_damaged_copy_of_a_worker_s_session_goes_there_too(
    tmp_path, monkeypatch, scripted
):
    """The list still knows the machine; without it the worker sends its copy again."""
    async with host_and_worker(tmp_path, monkeypatch) as one:
        sid, there, mirror = await _session_with_picture(one)
        await lifecycle.stop_session(one.service, sid)
        one.service.mirror.release(sid)
        index = get_session_index_default(one.sessions)
        reconcile_guarded(one.sessions, index, full_rescan=False)
        mirror.write_bytes(b"\0" * mirror.stat().st_size)
        reconcile_guarded(one.sessions, index, full_rescan=False)
        await one.leave()
        about = (await one.http.get(f"/sessions/{sid}/deletion")).json()
        assert (about["node"], about["node_away"]) == ("w1", True)
        answer = await one.http.delete(f"/sessions/{sid}")
        assert answer.status_code == 200, answer.text
        assert answer.json()["node_waits"] and not mirror.exists()
        await one.come_back()
        await wait_until(lambda: not there.exists())
        await wait_until(lambda: waiting_copies(one.sessions) == [])
        assert not mirror.exists()


@pytest.mark.parametrize(("artifacts", "restarted"), [(False, True), (True, False)])
async def test_a_worker_that_is_away_deletes_it_when_it_is_back(
    tmp_path, monkeypatch, scripted, artifacts, restarted
):
    """Also when the host was restarted in between; the session does not come back."""
    async with host_and_worker(tmp_path, monkeypatch) as one:
        sid, there, mirror = await _session_with_picture(one)
        await one.leave()
        about = (await one.http.get(f"/sessions/{sid}/deletion")).json()
        assert (about["node"], about["node_away"], about["files"]) == ("w1", True, 1)
        answer = await one.http.delete(f"/sessions/{sid}?artifacts={artifacts}")
        assert answer.status_code == 200, answer.text
        assert (answer.json()["node"], answer.json()["node_waits"]) == ("w1", True)
        assert not mirror.exists() and there.exists() and _has_picture(there)
        assert one.engine.list_graphs()
        if restarted:
            await one.restart_host()
        await one.come_back()
        await wait_until(lambda: not there.exists())
        await wait_until(lambda: waiting_copies(one.sessions) == [])
        await asyncio.sleep(0.3)
        assert not mirror.exists() and sid not in meta_for(one.service)
        assert not one.engine.list_graphs()
        assert _has_picture(there) is (not artifacts)


async def test_a_copy_sent_to_the_worker_goes_with_its_folder(tmp_path, monkeypatch):
    """The files made to resume a session on a worker are named by the session inside."""
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    copies = {}
    for name, sid in (("mine", "s1"), ("other", "s2"), ("mine", "s3")):
        path = copies[sid] = tmp_path / staged_path(
            sid.ljust(32, "0"), f"{name}.kohakutr"
        )
        path.parent.mkdir(parents=True)
        store = SessionStore(str(path))
        store.init_meta(sid, "agent", "/p", "/w", ["ann"])
        store.write_artifact(PICTURE, b"cat!")
        store.close()
    service = SimpleNamespace(engine=Terrarium())
    assert await on_node.saved_files(service, session_ids=["s1", "s2"]) == {
        "files": 2,
        "bytes": 8,
        "desks": 0,
    }
    await on_node.delete_saved(service, session_ids=["s1"], artifacts=True)
    await on_node.delete_saved(service, session_ids=["s2"])
    assert not copies["s1"].parent.exists()
    assert not copies["s2"].exists() and _has_picture(copies["s2"])
    assert copies["s3"].exists() and _has_picture(copies["s3"])


async def test_a_worker_keeps_the_pictures_that_a_fork_here_may_show(
    tmp_path, monkeypatch, scripted
):
    async with host_and_worker(tmp_path, monkeypatch) as one:
        sid, there, mirror = await _session_with_picture(one)
        await lifecycle.stop_session(one.service, sid)
        one.service.mirror.release(sid)
        source = SessionStore(str(mirror))
        source.fork(str(one.sessions / "fork.kohakutr"), at_event_id=1).close()
        source.close(update_status=False)
        # Deleting the fork leaves the session of the worker alone.
        await one.http.delete("/sessions/fork?artifacts=true")
        assert there.exists() and _has_picture(there)
        source = SessionStore(str(mirror))
        source.fork(str(one.sessions / "again.kohakutr"), at_event_id=1).close()
        source.close(update_status=False)
        # The same when only the worker has the file. Its folder stays, for what the
        # worker still sends.
        picture = artifacts_folder(mirror) / PICTURE
        shutil.move(picture, tmp_path / "aside.png")
        about = (await one.http.get(f"/sessions/{sid}/deletion")).json()
        assert (about["files"], about["shown_elsewhere"]) == (1, True)
        shutil.copy(tmp_path / "aside.png", picture)
        answer = await one.http.delete(f"/sessions/{sid}?artifacts=true")
        assert answer.json()["artifacts"] == "kept"
        assert not there.exists() and not mirror.exists()
        assert _has_picture(there) and _has_picture(mirror)


async def test_a_worker_that_cannot_do_it_is_asked_again(
    tmp_path, monkeypatch, scripted
):
    """Unless the session is on this computer again by then."""
    async with host_and_worker(tmp_path, monkeypatch) as one:
        sid, there, mirror = await _session_with_picture(one)
        await lifecycle.stop_session(one.service, sid)
        one.service.mirror.release(sid)
        backup = tmp_path / "backup.kohakutr"
        shutil.copy(mirror, backup)

        async def unknown(*_args, **_options):
            raise RuntimeError("no such operation")

        with monkeypatch.context() as patch:
            patch.setattr(one.service, "node_call", unknown)
            answer = await one.http.delete(f"/sessions/{sid}")
        assert answer.status_code == 200, answer.text
        assert answer.json()["node_waits"] and there.exists() and not mirror.exists()
        shutil.copy(backup, mirror)
        await delete_waiting_copies(one.service, "w1")
        assert there.exists() and mirror.exists()
        assert waiting_copies(one.sessions) == []
        # Deleted again, it goes for good.
        assert not (await one.http.delete(f"/sessions/{sid}")).json()["node_waits"]
        assert not there.exists() and not mirror.exists()


async def test_a_worker_that_stays_connected_deletes_it_a_moment_later(
    tmp_path, monkeypatch, scripted
):
    """Fault: only a worker that joined was asked again."""
    monkeypatch.setattr(rejoined, "DELETE_AGAIN_SECONDS", (0.05, 0.1))
    async with host_and_worker(tmp_path, monkeypatch) as one:
        sid, there, _mirror = await _session_with_picture(one)
        real, tries = on_node._delete, []

        def held_at_first(files, artifacts):
            tries.append(files)
            if len(tries) < 3:
                raise PermissionError("another program reads it")
            return real(files, artifacts)

        monkeypatch.setattr(on_node, "_delete", held_at_first)
        assert (await one.http.delete(f"/sessions/{sid}")).json()["node_waits"]
        await wait_until(lambda: not waiting_copies(one.sessions))
        assert not there.exists()


@pytest.mark.parametrize("artifacts", [False, True])
async def test_an_older_worker_deletes_it_by_its_files(
    tmp_path, monkeypatch, scripted, artifacts
):
    """Also the copies sent there before, and nothing of other sessions; a file that
    is still read there goes a moment later."""
    async with host_and_worker(tmp_path, monkeypatch, older=True) as one:
        sid, there, mirror = await _session_with_picture(one)
        resumed = tmp_path / "config" / "resume"
        copies = [resumed / f"{'a' * 32}-{sid}.kohakutr"]
        copies.append(resumed / ("b" * 32) / f"{sid}.kohakutr")
        others = [there.with_name(f"{sid}0.kohakutr"), resumed / "c-other.kohakutr"]
        for path in (*copies, *others):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"")
            (artifacts_folder(path) / PICTURE).parent.mkdir(parents=True)
            (artifacts_folder(path) / PICTURE).write_bytes(b"cat!")
        read = SessionStore.open_readonly(str(there))
        delete, asked = TerrariumFilesAdapter._op_delete, []

        async def deleted_while_read(self, body):
            if body["path"] != f"sessions/{there.name}":
                return await delete(self, body)
            asked.append(body["path"])
            try:
                return await delete(self, body)
            finally:
                read.close(update_status=False)

        monkeypatch.setattr(TerrariumFilesAdapter, "_op_delete", deleted_while_read)
        answer = await one.http.delete(f"/sessions/{sid}?artifacts={artifacts}")
        assert (answer.json()["node"], answer.json()["node_waits"]) == ("w1", False)
        # Windows does not let go of a file that is read; elsewhere it goes at once.
        assert len(asked) == (2 if os.name == "nt" else 1)
        assert waiting_copies(one.sessions) == []
        assert not one.engine.list_graphs()
        for path in (there, *copies):
            assert not path.exists()
        for path in (there, copies[1]):
            assert _has_picture(path) is (not artifacts)
        for path in others:
            assert path.exists() and _has_picture(path)


async def test_an_older_worker_with_another_folder_does_it_once_updated(
    tmp_path, monkeypatch, scripted
):
    async with host_and_worker(tmp_path, monkeypatch, older=True) as one:
        sid, there, _mirror = await _session_with_picture(one)
        await lifecycle.stop_session(one.service, sid)
        moved = there.rename(tmp_path / there.name)
        assert (await one.http.delete(f"/sessions/{sid}")).json()["node_waits"]
        assert [copy.node for copy in waiting_copies(one.sessions)] == ["w1"]
        assert moved.exists()


async def test_a_session_that_could_not_be_deleted_is_mirrored_on(
    tmp_path, monkeypatch, scripted
):
    async with host_and_worker(tmp_path, monkeypatch) as one:
        sid, there, mirror = await _session_with_picture(one)
        await one.leave()

        def in_use(*_args, **_options):
            raise PermissionError("in use")

        with monkeypatch.context() as patch:
            patch.setattr(
                "kohakuterrarium.studio.persistence.deletion.delete_session_files",
                in_use,
            )
            assert (await one.http.delete(f"/sessions/{sid}")).status_code == 409
        await one.come_back()
        [creature] = one.engine.list_creatures()
        assert (await creature.run("still here", timeout=30)).ok
        await wait_until(
            lambda: len(one.service.mirror.store_for(sid).get_events("ann")) > 4
            and there.exists(),
        )
        assert waiting_copies(one.sessions) == []


def test_a_deletion_without_a_server_leaves_a_note_for_it(tmp_path):
    """Only for a session that another machine ran, under the name it has there."""
    (tmp_path / "mirror").mkdir()
    for path, node in (
        (tmp_path / "here.kohakutr", ""),
        (tmp_path / "back.kohakutr", "_host"),
        (tmp_path / "mirror" / "far.kohakutr", "w1"),
        (tmp_path / "copy.kohakutr", "w1"),
    ):
        store = SessionStore(str(path))
        store.init_meta(path.stem, "agent", "/p", "/w", ["ann"])
        if node:
            store.meta["on_node"] = node
        store.close()
    for name in ("here", "back", "copy"):
        assert delete_saved(name, tmp_path, artifacts=True).workers == ()
    assert delete_saved("nobody", tmp_path).files == ()
    assert waiting_copies(tmp_path) == []
    [noted] = delete_saved("far", tmp_path, artifacts=True).workers
    assert waiting_copies(tmp_path, "w1") == [noted]
    assert (noted.node, noted.session_ids, noted.artifacts) == ("w1", ("far",), True)
    assert waiting_copies(tmp_path, "w2") == []
    assert delete_session_files("far", tmp_path) == []


def _in_two_formats(folder: Path, name: str, node: str) -> tuple[Path, Path]:
    """A session of ``node`` with a picture, and its file here in the new format."""
    old = folder / f"{name}.kohakutr"
    new = old.with_name(f"{old.name}-v{FORMAT_VERSION}")
    ran_there = given_to({}, node)
    for path, version, machines, pictures in (
        (old, OLD_FORMAT, ran_there, ["cat"]),
        (new, FORMAT_VERSION, given_to(ran_there, "_host"), ["cat", "dog"]),
    ):
        store = SessionStore(path)
        store.init_meta(name, "agent", "/cfg", str(folder), ["ann"])
        store.meta.update(machines)
        store.meta["format_version"] = version
        for picture in pictures:
            store.write_artifact(f"generated_images/{picture}.png", b"cat!")
        store.close()
    return old, new


def test_a_converted_session_is_counted_and_deleted_as_one(tmp_path):
    old, new = _in_two_formats(tmp_path, "s", "w1")
    (tmp_path / "mirror").mkdir()
    PathList(tmp_path / "mirror" / SAVED_PATHS_FILE).add("s", old)
    store = SessionStore(new)
    store.meta.update(given_to(store.meta, "w2"))
    store.close()
    about = describe_deletion("s", tmp_path)
    assert (about["files"], about["bytes"]) == (2, 12), "the old folder is freed too"
    assert about["nodes"] == ["w2", "w1"], "it went on here, then on w2"
    done = delete_saved("s", tmp_path, artifacts=True)
    assert {*done.files} >= {old, new} and done.artifacts == "deleted"
    assert not [*tmp_path.glob("s.*artifacts")]


def test_what_was_kept_of_screens_goes_with_the_session(tmp_path):
    """Nobody made these pictures on purpose, so none is left behind without the tick."""
    store = SessionStore(tmp_path / "s.kohakutr.v4")
    store.init_meta("s", "agent", "", "", ["alice"])
    store.write_artifact("screens/a.jpg", b"a page")
    store.write_artifact("generated_images/cat.png", b"cat")
    folder = store.artifacts_dir
    store.close()
    delete_saved("s", tmp_path, artifacts=False)
    assert [file.name for file in folder.rglob("*.*")] == ["cat.png"]


async def test_a_worker_keeps_the_pictures_of_a_copy_it_converted(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    folder = (tmp_path / "config" / staged_path("1" * 32, "s.kohakutr")).parent
    folder.mkdir(parents=True)
    old, new = _in_two_formats(folder, "s", "w1")
    shutil.rmtree(artifacts_folder(old))
    async with Terrarium() as engine:
        asked = {"session_ids": ["s"], "artifacts": False}
        await on_node.delete_saved(SimpleNamespace(engine=engine), **asked)
    assert not old.exists() and not new.exists()
    assert (artifacts_folder(new) / "generated_images/dog.png").is_file()


@pytest.mark.parametrize("now", ["w1", "_host"])
async def test_every_machine_that_ran_it_deletes_its_copy(
    tmp_path, monkeypatch, scripted, now
):
    """One that is away does so later, and is the one that is named."""
    async with host_and_worker(tmp_path, monkeypatch) as one:
        sid, there, mirror = await _session_with_picture(one)
        await lifecycle.stop_session(one.service, sid)
        store = one.service.mirror.store_for(sid)
        for node in ("w2", now):
            store.meta.update(given_to(store.meta, node))
        before = {"w1": ["w2"], "_host": ["w2", "w1"]}[now]
        assert store.meta["former_nodes"] == before
        one.service.mirror.release(sid)
        about = (await one.http.get(f"/sessions/{sid}/deletion")).json()
        assert (about["node"], about["node_away"]) == ("w2", True)
        answer = (await one.http.delete(f"/sessions/{sid}")).json()
        assert (answer["node"], answer["node_waits"]) == ("w2", True)
        assert not there.exists() and not mirror.exists()
        assert [copy.node for copy in waiting_copies(one.sessions)] == ["w2"]
