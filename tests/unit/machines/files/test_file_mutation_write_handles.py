"""After a change that failed a file is free again, unless it may still be open."""

import pytest

from kohakuterrarium.machines.answers.terrarium import file_mutations as mut
from kohakuterrarium.session.occupancy.gate import (
    REASON_LEGACY_RELEASE_UNCERTAIN,
    try_fast,
)
from tests.unit.machines.files.file_mutation_enrollment_helpers import (
    assert_idle,
    plain_file,
)


def _may_be_open(path):
    reason = try_fast(path, eligible=True).reason
    return reason == REASON_LEGACY_RELEASE_UNCERTAIN


@pytest.mark.parametrize("fails", [("write",), ("close",), ("write", "close")])
def test_a_write_that_fails_says_why(tmp_path, monkeypatch, fails):
    path = tmp_path / "target.bin"

    class Handle:
        def _do(self, what):
            if what in fails:
                raise OSError(f"{what} failed")

        def write(self, _data):
            self._do("write")

        def close(self):
            self._do("close")

    monkeypatch.setattr(mut, "open", lambda *_: Handle(), raising=False)
    with pytest.raises(OSError, match=f"{fails[0]} failed") as caught:
        mut.write_bytes_enrolled(path, b"data")
    if len(fails) > 1:
        assert "close failed" in str(caught.value.__cause__)
    if "close" in fails:
        assert _may_be_open(path)
    else:
        assert_idle(path)


def test_an_open_that_fails_may_have_opened_the_file(tmp_path, monkeypatch):
    path = tmp_path / "unknown-open.bin"
    failure = OSError("factory failed after opening")

    def opener(*_args):
        raise failure

    monkeypatch.setattr(mut, "open", opener, raising=False)
    with pytest.raises(OSError) as caught:
        mut.write_bytes_enrolled(path, b"content")
    assert caught.value is failure and _may_be_open(path)


@pytest.mark.parametrize("call", ["replace", "unlink"])
def test_a_locked_file_is_free_again_afterwards(tmp_path, monkeypatch, call):
    source = plain_file(tmp_path, "src.bin", b"new")
    path = plain_file(tmp_path, "dst.bin", b"old")

    def locked(*_args, **_more):
        raise PermissionError(13, "locked")

    with monkeypatch.context() as system:
        system.setattr(mut.os, call, locked)
        with pytest.raises(PermissionError):
            if call == "replace":
                mut.replace_enrolled(source, path)
            else:
                mut.unlink_enrolled(path)
    assert source.exists() and path.read_bytes() == b"old"
    assert_idle(source)
    assert_idle(path)
