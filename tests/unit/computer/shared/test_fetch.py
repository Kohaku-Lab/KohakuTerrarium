"""Fetching a file whole or not at all, and unpacking archives."""

import hashlib
import os
import stat
import zipfile

import httpx
import pytest

from kohakuterrarium.computer.shared import fetch
from kohakuterrarium.computer.errors import PlaceUnavailableError

DATA = b"x" * 3_000_000


@pytest.fixture
def answer(monkeypatch):
    """What the server says to the next request."""
    said = {"status": 200}

    def serve(request):
        if said["status"] == 0:
            raise httpx.ConnectError("no route", request=request)
        if said["status"] == 1:
            raise httpx.ReadTimeout("", request=request)
        return httpx.Response(said["status"], content=DATA)

    client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **more: client(**more | {"transport": httpx.MockTransport(serve)}),
    )
    return said


@pytest.mark.parametrize("kind", ["sha1", "sha256"])
async def test_a_file_arrives_with_its_progress(answer, tmp_path, kind):
    target, seen = tmp_path / "new" / "file", []
    checksum = hashlib.new(kind, DATA).hexdigest()
    await fetch.fetch_file("https://x/f", target, checksum, seen.append)
    assert target.read_bytes() == DATA and seen[-1] == len(DATA)
    assert os.listdir(target.parent) == ["file"]


async def test_a_damaged_or_missing_file_leaves_nothing(answer, tmp_path):
    with pytest.raises(PlaceUnavailableError, match="damaged"):
        await fetch.fetch_file("https://x/f", tmp_path / "file", "0" * 40)
    answer["status"] = 404
    with pytest.raises(PlaceUnavailableError, match="404"):
        await fetch.fetch_file("https://x/f", tmp_path / "file", "0" * 40)
    answer["status"] = 0
    with pytest.raises(PlaceUnavailableError, match="no route"):
        await fetch.fetch_text("https://x/list")
    answer["status"] = 1
    with pytest.raises(PlaceUnavailableError, match="no answer in time"):
        await fetch.fetch_file("https://x/f", tmp_path / "file", "0" * 40)
    assert not os.listdir(tmp_path)


def _archive(path, *entries: tuple[str, int, str]):
    with zipfile.ZipFile(path, "w") as archive:
        for name, mode, text in entries:
            entry = zipfile.ZipInfo(name)
            entry.external_attr = mode << 16
            archive.writestr(entry, text)
    return path


def test_rights_and_links_are_kept(tmp_path):
    archive = _archive(
        tmp_path / "a.zip",
        ("lib/real.so", stat.S_IFREG | 0o755, "code"),
        ("lib/name.so", stat.S_IFLNK | 0o777, "real.so"),
    )
    fetch.unpack(archive, tmp_path / "out")
    assert (tmp_path / "out/lib/name.so").read_text() == "code"
    if os.name != "nt":
        assert (tmp_path / "out/lib/real.so").stat().st_mode & 0o111


LINK = stat.S_IFLNK | 0o777


@pytest.mark.parametrize(
    "entries",
    [
        [("lib/x", LINK, "../../secret")],
        # The link itself lies outside and points in.
        [("in", stat.S_IFREG, "code"), ("../kept", LINK, "out/in")],
        # The second link turns what the first one says into a way out.
        pytest.param(
            [
                ("a/r/f", stat.S_IFREG, "code"),
                ("p/f", stat.S_IFREG, "code"),
                ("x", LINK, "p/q/r/../../../kept"),
                ("p/q", LINK, "../a"),
            ],
            marks=pytest.mark.skipif(os.name == "nt", reason="needs links to folders"),
        ),
    ],
)
def test_a_link_that_leads_out_is_refused(tmp_path, entries):
    kept = tmp_path / "kept"
    kept.write_text("mine")
    archive = _archive(tmp_path / "a.zip", *entries)
    with pytest.raises(PlaceUnavailableError, match="leads out"):
        fetch.unpack(archive, tmp_path / "out")
    assert kept.read_text() == "mine"
