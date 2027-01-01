"""A session that is given up takes nothing from whoever else is in its file."""

import asyncio
import contextlib

import pytest

from kohakuterrarium.session.occupancy.gate import resource_gate
from kohakuterrarium.session.readonly import metadata
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.removal import remove_session
from kohakuterrarium.terrarium.session.autosession import open_minted


def _write(store, text):
    store.append_event("ada", "user_input", {"content": text})


def _written(path):
    with contextlib.closing(SessionStore.open_readonly(path)) as store:
        return [event["content"] for event in store.get_events("ada")]


def _opener(path, writer_lock=True):
    def opened():
        store = SessionStore(path, writer_lock=writer_lock)
        store.init_meta("x", "agent", "", "", ["ada"])
        return store

    return opened


async def test_one_that_goes_on_while_the_maker_gives_up_keeps_what_it_writes(tmp_path):
    for n in range(10):
        path = tmp_path / f"{n}.kohakutr"
        first = await open_minted(_opener(path))
        assert first.created
        # As one that is about to close, which is waited for.
        first.store.note_leaving()
        _, second = await asyncio.gather(first.discard(), open_minted(_opener(path)))
        _write(second.store, "still here")
        await asyncio.to_thread(second.store.close)
        assert _written(path) == ["still here"]


async def test_one_that_is_given_up_while_it_is_looked_at_is_made_anew(
    tmp_path, monkeypatch
):
    path = tmp_path / "x.kohakutr"
    first = await open_minted(_opener(path))
    opened = metadata.KVault

    def late(*args, **options):
        # Closed and deleted between the look for the file and its opening.
        first.store.discard()
        assert not path.exists()
        return opened(*args, **options)

    monkeypatch.setattr(metadata, "KVault", late)
    second = await open_minted(_opener(path))
    assert second.created
    _write(second.store, "still here")
    await asyncio.to_thread(second.store.close)
    assert _written(path) == ["still here"]
    assert not resource_gate.snapshot(path).legacy_uncertain


@pytest.mark.parametrize("gives_up", ["maker", "other"])
async def test_one_without_the_lock_never_takes_the_file_of_the_other(
    tmp_path, gives_up
):
    path = tmp_path / "x.kohakutr"
    maker = await open_minted(_opener(path))
    other = await open_minted(_opener(path, writer_lock=False))
    assert (maker.created, other.created) == (True, False)
    leaves, stays = (maker, other) if gives_up == "maker" else (other, maker)
    _write(stays.store, "before")
    await leaves.discard()
    _write(stays.store, "after")
    await asyncio.to_thread(stays.store.close)
    assert _written(path) == ["before", "after"]


async def test_a_session_that_another_program_has_stays_whole(tmp_path):
    path = tmp_path / "x.kohakutr"
    with contextlib.closing(SessionStore(path, writer_lock=True)) as store:
        _write(store, "mine")
        store.flush()
        assert not remove_session(path)
        _write(store, "and on")
    assert _written(path) == ["mine", "and on"]
    assert remove_session(path)
    assert not list(tmp_path.iterdir())
