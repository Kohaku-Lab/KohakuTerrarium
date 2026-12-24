"""Files of another machine: what its answers mean here."""

import base64

import pytest

from kohakuterrarium.studio.files import RemoteFiles, RemoteFilesError


class _Machine:
    """Answers every request with the same body."""

    def __init__(self, answer):
        self._answer = answer

    async def request(self, *, to_node, namespace, type, body, timeout):
        return self._answer


async def test_the_bytes_of_a_file_arrive_with_their_hash():
    sent = {"bytes_b64": base64.b64encode(b"hello").decode("ascii"), "sha256": "abc"}
    files = RemoteFiles(_Machine(sent), "w1")
    assert await files.read("config://", "x") == (b"hello", "abc")


async def test_a_bundle_that_stopped_half_way_says_what_is_missing():
    answer = {
        "deployed": ["a"],
        "conflicts": [],
        "partial": True,
        "remaining": ["b"],
        "error": "failed to commit 'b': disk full",
    }
    files = RemoteFiles(_Machine(answer), "w1")
    out = await files.push_bundle("recipe://", {"a": ("h", b"x")})
    assert (out["partial"], out["remaining"]) == (True, ["b"])
    assert "disk full" in out["error"]


@pytest.mark.parametrize(
    "kind, error",
    [
        ("not_found", FileNotFoundError),
        ("invalid", ValueError),
        ("denied", PermissionError),
        ("unknown", RemoteFilesError),
    ],
)
async def test_a_refusal_is_raised_as_its_own_error(kind, error):
    files = RemoteFiles(_Machine({"error": {"kind": kind, "message": "no"}}), "w1")
    with pytest.raises(error, match="no"):
        await files.stat("config://", "x")
