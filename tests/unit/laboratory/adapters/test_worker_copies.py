"""What a machine keeps of the copies of one session that it was sent."""

import asyncio
from pathlib import Path

import pytest

from kohakuterrarium.laboratory.adapters._worker_copies import settle_copy
from kohakuterrarium.session.resume.staged import staged_path
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.node.sessions.deleting import delete_saved
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium


@pytest.fixture
def sent(tmp_path, monkeypatch):
    """Sends a copy of the session ``s1`` with these files; the path it has here."""
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))

    def send(number: int, files: dict[str, bytes], session_id: str = "s1") -> Path:
        path = tmp_path / staged_path(f"{number:032x}", f"{session_id}.kohakutr")
        path.parent.mkdir(parents=True)
        store = SessionStore(path)
        store.init_meta(session_id, "agent", "", "", ["cat"])
        for name, data in files.items():
            store.write_artifact(name, data)
        store.close()
        return path

    return send


def held(path: Path) -> dict[str, bytes]:
    folder = path.with_suffix(".artifacts")
    return {one.name: one.read_bytes() for one in folder.rglob("*") if one.is_file()}


def test_a_copy_gives_way_only_to_a_newer_one_that_was_sent_back_too(sent):
    """A file that is nowhere else, or that the history names, is not lost."""
    first = sent(1, {"a.png": b"a", "only.png": b"only"})
    unsent = sent(2, {"b.png": b"b"})
    other = sent(3, {}, session_id="s2")
    settle_copy(other, "s2")
    settle_copy(first, "s1")
    assert first.exists()

    newest = sent(4, {"a.png": b"a"})
    assert first.exists()
    settle_copy(newest, "s1")

    assert [path.exists() for path in (first, unsent, other, newest)] == [
        False,
        True,
        True,
        True,
    ]
    assert held(first) == {"a.png": b"a", "only.png": b"only"}
    again = first.with_suffix(".artifacts") / "a.png"
    assert again.samefile(newest.with_suffix(".artifacts") / "a.png")

    # What the user deleted in the newest one does not stay in an older one.
    store = SessionStore(newest)
    store.delete_artifact("a.png")
    store.close()
    settle_copy(newest, "s1")
    assert held(first) == {"only.png": b"only"}


@pytest.mark.parametrize("artifacts", [False, True])
def test_the_files_of_older_copies_go_with_their_session(sent, artifacts):
    copies = [sent(number, {"a.png": b"a"}) for number in (1, 2)]
    for path in copies:
        settle_copy(path, "s1")

    async def delete() -> None:
        async with Terrarium() as engine:
            await delete_saved(
                LocalTerrariumService(engine), session_ids=["s1"], artifacts=artifacts
            )

    asyncio.run(delete())
    assert not any(path.exists() for path in copies)
    assert [bool(held(path)) for path in copies] == [not artifacts] * 2
