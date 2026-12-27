"""The last step of a file that came in pieces, and a list while files go."""

from pathlib import Path

import pytest

from kohakuterrarium.machines.answers.terrarium import file_mutations as mut
from kohakuterrarium.machines.answers.terrarium import files
from tests.unit.machines.files.file_mutation_enrollment_helpers import (
    assert_idle,
    b64,
    make_files_adapter,
    msg,
    sha,
)

SCOPE = "recipe://edges"


@pytest.fixture
def adapter(monkeypatch, tmp_path):
    return make_files_adapter(monkeypatch, tmp_path)


@pytest.fixture
def folder(tmp_path):
    folder = tmp_path / "kt-config" / "recipes" / "edges"
    folder.mkdir(parents=True)
    return folder


async def _sent(adapter, payload: bytes, **extra) -> dict:
    """Every piece of ``sess.kohakutr`` arrived; what its commit is asked with."""
    body = {"scope": SCOPE, "path": "sess.kohakutr", "total_size": len(payload)}
    body |= {"sha256": sha(payload), **extra}
    begin = await adapter._dispatch(msg("write_begin", body))
    named = {"transfer_id": begin["transfer_id"]}
    piece = {**named, "seq": 0, "bytes_b64": b64(payload)}
    assert await adapter._dispatch(msg("write_chunk", piece)) == {
        "received": len(payload)
    }
    return named


def _locked(*_args, **_more):
    raise PermissionError(13, "locked")


async def test_a_file_that_cannot_be_read_is_replaced(adapter, folder, monkeypatch):
    target = folder / "sess.kohakutr"
    target.write_bytes(b"not readable")
    named = await _sent(adapter, b"the new one")
    monkeypatch.setattr(files, "_hash_file_async", _locked)
    commit = await adapter._dispatch(msg("write_commit", named))
    assert commit["written"] == 11 and target.read_bytes() == b"the new one"


async def test_a_file_that_changed_meanwhile_stays(adapter, folder):
    target = folder / "sess.kohakutr"
    target.write_bytes(b"on-disk")
    named = await _sent(adapter, b"replacement", expect_hash="that of another content")
    commit = await adapter._dispatch(msg("write_commit", named))
    assert commit["error"]["kind"] == "invalid"
    assert [path.name for path in folder.iterdir()] == ["sess.kohakutr"]
    assert target.read_bytes() == b"on-disk"
    assert_idle(target)


@pytest.mark.parametrize("sent", [b"already there", b"another file!"])
async def test_the_same_content_needs_no_replace_of_a_locked_file(
    adapter, folder, monkeypatch, sent
):
    target = folder / "sess.kohakutr"
    target.write_bytes(b"already there")
    named = await _sent(adapter, sent)
    monkeypatch.setattr(mut.os, "replace", _locked)
    commit = await adapter._dispatch(msg("write_commit", named))
    # Who sent another one is told that the file was not replaced.
    assert ("skipped_replace" in commit) is (sent != b"already there")
    assert (commit["written"], commit["sha256"]) == (13, sha(sent))
    assert [path.name for path in folder.iterdir()] == ["sess.kohakutr"]
    assert target.read_bytes() == b"already there"
    # That transfer is over.
    for step in ("write_chunk", "write_commit"):
        gone = await adapter._dispatch(msg(step, named))
        assert gone["error"]["kind"] == "not_found"


async def test_a_commit_that_was_denied_can_be_tried_again(
    adapter, folder, monkeypatch
):
    named = await _sent(adapter, b"fresh")
    with monkeypatch.context() as system:
        system.setattr(mut.os, "replace", _locked)
        commit = await adapter._dispatch(msg("write_commit", named))
    assert commit["error"]["kind"] == "denied"
    again = await adapter._dispatch(msg("write_commit", named))
    assert again == {"written": 5, "sha256": sha(b"fresh")}
    assert (folder / "sess.kohakutr").read_bytes() == b"fresh"


async def test_a_list_leaves_out_a_file_that_goes_meanwhile(
    adapter, folder, monkeypatch
):
    (folder / "good.txt").write_bytes(b"ok")
    (folder / "ghost.txt").write_bytes(b"gone")
    real_stat = Path.stat

    def flaky_stat(self, *args, **kwargs):
        if self.name == "ghost.txt":
            raise OSError("vanished between iterdir and stat")
        return real_stat(self, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", flaky_stat)
    out = await adapter._dispatch(msg("list", {"scope": SCOPE}))
    assert [entry["name"] for entry in out["entries"]] == ["good.txt"]
