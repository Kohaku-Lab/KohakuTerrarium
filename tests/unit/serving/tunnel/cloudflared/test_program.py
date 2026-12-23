"""Getting the program from a local stand-in of the release page."""

import hashlib
import io
import os
import tarfile
from dataclasses import dataclass, replace

import pytest

from kohakuterrarium.launcher import downloader
from kohakuterrarium.serving.tunnel.cloudflared import program as program_mod
from kohakuterrarium.serving.tunnel.cloudflared.program import (
    CloudflaredProgram,
    ProgramError,
)
from kohakuterrarium.serving.tunnel.cloudflared.release import ReleaseFile

BYTES = b"program" * 50_000


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _archive(name="cloudflared", kind=tarfile.REGTYPE) -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as tar:
        entry = tarfile.TarInfo(name)
        entry.size, entry.type = len(BYTES), kind
        entry.linkname = "/etc/passwd"
        tar.addfile(entry, io.BytesIO(BYTES))
    return out.getvalue()


@dataclass
class _Site:
    """What the release page serves, and what was asked of it."""

    data: bytes
    asked: list

    def urlopen(self, request, timeout):
        self.asked.append(request.full_url)
        answer = io.BytesIO(self.data)
        answer.headers = {"Content-Length": str(len(self.data))}
        answer.geturl = lambda: "https://release-assets.githubusercontent.com/x"
        return answer


@pytest.fixture
def site(monkeypatch):
    site = _Site(BYTES, [])
    monkeypatch.setattr(downloader.urllib.request, "urlopen", site.urlopen)
    monkeypatch.setenv("PATH", "")
    return site


PLAIN = ReleaseFile("cloudflared-linux-amd64", len(BYTES), _hash(BYTES))


@pytest.fixture
def folder(tmp_path):
    folder = tmp_path / "programs"
    folder.mkdir()
    return folder


def _names(folder) -> list[str]:
    return sorted(path.name for path in folder.iterdir())


def test_a_download_with_the_right_fingerprint_is_kept(site, folder):
    (folder / "cloudflared-2025.1.0").write_bytes(b"old")
    program = CloudflaredProgram(folder, PLAIN)
    assert program.available and not program.present
    with pytest.raises(ProgramError, match="program_missing"):
        program.path()
    steps = []
    program.download(lambda done, total: steps.append((done, total)))
    assert steps[-1] == (len(BYTES), len(BYTES))
    assert site.asked == [PLAIN.url]
    assert program.present and program.path().read_bytes() == BYTES
    # Neither the download nor an older release stays behind.
    assert _names(folder) == [program.path().name]


def test_anything_else_is_thrown_away(site, folder):
    site.data = BYTES[:-1] + b"X"
    program = CloudflaredProgram(folder, PLAIN)
    with pytest.raises(ProgramError) as refused:
        program.download(lambda done, total: None)
    assert refused.value.reason == "fingerprint_wrong"
    assert not program.present and _names(folder) == []


def test_a_program_changed_later_is_not_started(site, folder):
    program = CloudflaredProgram(folder, PLAIN)
    program.download(lambda done, total: None)
    program.path().write_bytes(b"something else")
    with pytest.raises(ProgramError, match="fingerprint_wrong"):
        program.path()
    assert not program.present


def test_the_program_of_an_archive_is_checked_too(site, folder):
    site.data = _archive()
    file = ReleaseFile("cloudflared-darwin-arm64.tgz", 1, _hash(site.data), "")
    good = replace(file, program_sha256=_hash(BYTES))
    program = CloudflaredProgram(folder / "good", good)
    program.download(lambda done, total: None)
    assert program.path().read_bytes() == BYTES
    bad = CloudflaredProgram(folder / "bad", replace(file, program_sha256="0" * 64))
    with pytest.raises(ProgramError, match="fingerprint_wrong"):
        bad.download(lambda done, total: None)
    assert _names(folder / "bad") == []


@pytest.mark.parametrize(
    "name, kind",
    [("../cloudflared", tarfile.REGTYPE), ("cloudflared", tarfile.SYMTYPE)],
)
def test_an_archive_without_the_plain_program_is_refused(site, folder, name, kind):
    site.data = _archive(name, kind)
    file = ReleaseFile("cloudflared-darwin-arm64.tgz", 1, _hash(site.data), "0" * 64)
    with pytest.raises(ProgramError, match="fingerprint_wrong"):
        CloudflaredProgram(folder, file).download(lambda done, total: None)
    assert _names(folder) == []


def test_no_connection_is_told_apart_from_a_wrong_file(site, folder, monkeypatch):
    def down(request, timeout):
        raise OSError("no route")

    monkeypatch.setattr(downloader.urllib.request, "urlopen", down)
    with pytest.raises(ProgramError) as failed:
        CloudflaredProgram(folder, PLAIN).download(lambda done, total: None)
    assert failed.value.reason == "download_failed"


def test_a_program_the_user_installed_is_used(site, folder, monkeypatch):
    monkeypatch.setattr(program_mod, "file_for_this_computer", lambda: None)
    program = CloudflaredProgram(folder)
    assert not program.available and program.size == 0
    with pytest.raises(ProgramError, match="not_supported"):
        program.download(lambda done, total: None)
    name = "cloudflared.exe" if os.name == "nt" else "cloudflared"
    installed = folder.parent / "bin" / name
    installed.parent.mkdir()
    installed.write_bytes(b"MZ")
    installed.chmod(0o755)
    # A program that lies in the folder KT was started in is not an installed one.
    monkeypatch.chdir(installed.parent)
    for path in ("", ".", str(folder)):
        monkeypatch.setenv("PATH", path)
        assert not program.present
    monkeypatch.setenv("PATH", str(installed.parent))
    assert program.available and program.present
    assert program.path().samefile(installed) and site.asked == []
