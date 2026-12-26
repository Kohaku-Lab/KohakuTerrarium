"""Files of a saved session: only its own, and none made by asking."""

from functools import partial

import pytest

from kohakuterrarium.errors import (
    InvalidRequestError,
    NotFoundError,
    SessionNotFoundError,
)

from kohakuterrarium.studio.persistence import fork as fork_mod, history as history_mod
from kohakuterrarium.studio.persistence.artifacts import folder as artifacts_mod


def test_a_name_with_a_folder_part_is_refused(tmp_path):
    (tmp_path / "theirs" / "s.artifacts").mkdir(parents=True)
    (tmp_path / "mine").mkdir()
    for name in ("../theirs/s", str(tmp_path / "theirs" / "s")):
        with pytest.raises(NotFoundError):
            artifacts_mod.resolve_artifacts_dir(name, tmp_path / "mine")


def test_a_part_of_a_name_is_enough_unless_the_whole_one_is_asked_for(tmp_path):
    (tmp_path / "my-alice-run.kohakutr").touch()
    pictures = tmp_path / "my-alice-run.artifacts"
    pictures.mkdir()
    find = partial(artifacts_mod.resolve_artifacts_dir, "alice", tmp_path)
    assert find(isolated=True) == pictures
    with pytest.raises(NotFoundError):
        find(isolated=True, partial=False)


@pytest.mark.parametrize("asked", ["/etc/passwd", "../escape", "a/../../outside.png"])
def test_a_file_outside_the_artifacts_is_refused(tmp_path, asked):
    artifacts = tmp_path / "art"
    artifacts.mkdir()
    (tmp_path / "outside.png").write_bytes(b"x")
    with pytest.raises(InvalidRequestError):
        artifacts_mod.resolve_artifact_file(artifacts, asked)


async def test_asking_for_a_missing_session_creates_no_file(tmp_path):
    ghost = tmp_path / "ghost.kohakutr"
    with pytest.raises(SessionNotFoundError):
        history_mod.history_index_payload(ghost)
    with pytest.raises(SessionNotFoundError):
        history_mod.history_payload(ghost, "alice")
    with pytest.raises(SessionNotFoundError):
        await fork_mod.fork_session_handler(
            ghost, at_event_id=1, mutate_kind=None, mutate_args=None, name=None
        )
    assert not ghost.exists()
