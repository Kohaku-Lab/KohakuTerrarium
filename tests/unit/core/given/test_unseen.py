"""Where a creature finds a given picture."""

import os

import pytest

from kohakuterrarium.core.given.unseen import picture_place
from kohakuterrarium.llm.message import ImagePart
from kohakuterrarium.session.store import SessionStore


@pytest.mark.skipif(os.name == "nt", reason="chmod closes no folder there")
def test_a_picture_told_of_in_a_closed_folder_is_found_in_the_session(tmp_path):
    """A session that another account of the computer saved names its folders."""
    closed = tmp_path / "of another account"
    closed.mkdir()
    (closed / "a.png").write_bytes(b"PNG")
    store = SessionStore(tmp_path / "own.kohakutr")
    try:
        store.write_artifact("given_images/0123456789abcdef/a.png", b"PNG")
        part = ImagePart(
            url="/api/sessions/own/artifacts/given_images/0123456789abcdef/a.png",
            place=str(closed / "a.png"),
        )
        closed.chmod(0)
        if os.access(closed, os.X_OK):
            pytest.skip("this account opens every folder")
        place = picture_place(part, store)
        assert place.startswith(str(store.artifacts_dir))
        with open(place, "rb") as copy:
            assert copy.read() == b"PNG"
    finally:
        closed.chmod(0o700)
        store.close()
