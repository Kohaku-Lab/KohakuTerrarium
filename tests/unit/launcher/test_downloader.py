"""downloader: only a verified archive lands, and nothing in it leaves its folder."""

import hashlib
import io
import os
import tarfile

import pytest

from kohakuterrarium.launcher import downloader
from kohakuterrarium.launcher.downloader import DownloadError

URL = "https://example.test/blob"
BODY = b"x" * 200_000
DIGEST = hashlib.sha256(BODY).hexdigest()


def test_a_verified_file_lands_whatever_the_progress_display_does(web, tmp_path):
    web.serve(URL, BODY)
    seen = []

    def progress(done, total):
        seen.append((done, total))
        raise RuntimeError("display gone")

    dest = tmp_path / "downloads" / "out.bin"
    downloader.download_to(URL, dest, DIGEST.upper(), progress=progress)

    assert dest.read_bytes() == BODY
    assert len(seen) > 1 and seen[-1] == (len(BODY), len(BODY))
    assert [entry.name for entry in dest.parent.iterdir()] == ["out.bin"]


@pytest.mark.parametrize(
    ("url", "landed", "digest"),
    [
        (URL, None, "0" * 64),
        ("http://example.test/blob", None, DIGEST),
        (URL, "http://example.test/blob", DIGEST),
    ],
    ids=["checksum", "plain-http", "redirect-to-plain-http"],
)
def test_what_cannot_be_trusted_leaves_no_file(web, tmp_path, url, landed, digest):
    web.serve(url, BODY, landed=landed)
    with pytest.raises(DownloadError):
        downloader.download_to(url, tmp_path / "downloads" / "out.bin", digest)
    assert not list(tmp_path.glob("downloads/*"))


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("../../../etc/passwd", tarfile.REGTYPE),
        ("symlink", tarfile.SYMTYPE),
        ("hardlink", tarfile.LNKTYPE),
        ("device", tarfile.CHRTYPE),
        ("fifo", tarfile.FIFOTYPE),
    ],
)
def test_an_unsafe_member_stops_the_archive_before_it_is_written(tmp_path, name, kind):
    archive = tmp_path / "evil.tar.gz"
    with tarfile.open(str(archive), mode="w:gz") as tar:
        tar.addfile(tarfile.TarInfo("harmless"), io.BytesIO())
        member = tarfile.TarInfo(name)
        member.type = kind
        member.linkname = "/etc/passwd"
        tar.addfile(member)
    with pytest.raises(DownloadError):
        downloader.extract_tarball(archive, tmp_path / "out")
    assert {entry.name for entry in (tmp_path / "out").iterdir()} <= {"harmless"}
    assert not (tmp_path.parents[1] / "etc").exists()


def test_an_unknown_kind_of_archive_is_refused(tmp_path):
    archive = tmp_path / "weird.7z"
    archive.write_bytes(b"\x00")
    with pytest.raises(DownloadError):
        downloader.extract_tarball(archive, tmp_path / "out")


def test_a_damaged_archive_is_a_download_error(tmp_path):
    """Any other error would end the start instead of asking the feed for a release."""
    zstandard = pytest.importorskip("zstandard")
    plain = tmp_path / "plain.tar"
    with tarfile.open(plain, "w") as tar:
        info = tarfile.TarInfo("site-packages/x.bin")
        info.size = 400_000
        tar.addfile(info, io.BytesIO(os.urandom(info.size)))
    packed = zstandard.ZstdCompressor().compress(plain.read_bytes())
    middle = len(packed) // 2
    for number, damaged in enumerate(
        (packed[:middle], b"no archive", packed[:4] + b"\xff" * 64 + packed[68:])
    ):
        archive = tmp_path / f"{number}.tar.zst"
        archive.write_bytes(damaged)
        with pytest.raises(downloader.DownloadError):
            downloader.extract_tarball(archive, tmp_path / str(number))
