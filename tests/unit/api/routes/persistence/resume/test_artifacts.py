"""Which pictures a caller's resume may take from the disk of this server."""

import pytest

from kohakuterrarium.api.auth.host_paths import HostPaths
from kohakuterrarium.api.routes.persistence.resume.artifacts import bringing_pictures
from kohakuterrarium.api.work_folders import WorkFolders
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.artifacts import carried_name


@pytest.fixture
def saved(tmp_path, monkeypatch):
    """A saved session whose history names a picture in KT's own data and one outside."""
    config = tmp_path / "config"
    config.mkdir()
    monkeypatch.setenv("KT_CONFIG_DIR", str(config))
    pictures = [config / "keys.png", tmp_path / "open.png"]
    for picture in pictures:
        picture.write_bytes(picture.name.encode())
    path = tmp_path / "s1.kohakutr"
    store = SessionStore(str(path))
    store.init_meta("s1", "agent", "/c", "/w", ["alpha"])
    content = [
        {"type": "image_url", "image_url": {"url": one.as_uri()}} for one in pictures
    ]
    store.append_event(
        "alpha", "user_message", {"content": content}, turn_index=1, branch_id=1
    )
    store.close()
    folder = tmp_path / "s1.artifacts"
    return path, [folder / carried_name(one.as_posix()) for one in pictures]


async def test_an_operator_takes_every_picture_along(saved):
    path, (private, outside) = saved
    work = WorkFolders(HostPaths(everything=True))
    await bringing_pictures(None, None, work, path, "w1")()
    assert (private.read_bytes(), outside.read_bytes()) == (b"keys.png", b"open.png")


async def test_others_take_only_what_they_may_read(saved):
    path, (private, outside) = saved
    await bringing_pictures(None, None, WorkFolders(HostPaths()), path, "w1")()
    assert outside.read_bytes() == b"open.png"
    assert not private.exists()
