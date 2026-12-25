"""``fetch_sandbox.py``: download, check, unpack and place the programs of Android."""

import hashlib
import io
import json
import tarfile
import urllib.error

import pytest

from tests.helpers.scripts import load_script

fetch_sandbox = load_script("packaging/android/fetch_sandbox.py")

PROGRAM = b"#!/system/bin/sh\necho hi\n"
URL = "https://example.com/tool"
PLACEHOLDER = "https://example.invalid/PLACEHOLDER_tool"


def _archive(name: str) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        member = tarfile.TarInfo(name)
        member.size = len(PROGRAM)
        tar.addfile(member, io.BytesIO(PROGRAM))
    return buffer.getvalue()


@pytest.fixture
def fetch(tmp_path, monkeypatch):
    """Fetch the one program ``tool`` that ``URL`` serves; returns the exit code."""

    def run(served: bytes, *, url=URL, sha256=None, archive="", **options) -> int:
        def urlopen(request, **_kwargs):
            if request.full_url != URL:
                raise urllib.error.URLError("no such address")
            return io.BytesIO(served)

        monkeypatch.setattr(fetch_sandbox.urllib.request, "urlopen", urlopen)
        manifest = tmp_path / "manifest.toml"
        unpack = 'archive_type = "tar.gz"\n  arch_tag = "aarch64"' if archive else ""
        manifest.write_text(f"""
abis = ["arm64-v8a"]
[[binaries]]
name = "tool"
version = "1.0"
extract_from_archive = "{archive}"
  [[binaries.artifacts]]
  abi = "arm64-v8a"
  url = "{url}"
  sha256 = "{sha256 or hashlib.sha256(served).hexdigest()}"
  {unpack}
""")
        options = {"refresh": False, "check_only": False} | options
        return fetch_sandbox.fetch_all(
            manifest=manifest,
            out=tmp_path / "out",
            cache=tmp_path / "cache",
            **options,
        )

    return run


@pytest.mark.parametrize(
    ("served", "archive"),
    [(PROGRAM, ""), (_archive("tool-aarch64-linux/bin"), "tool-{arch_tag}-linux/bin")],
    ids=["plain", "archive"],
)
def test_a_checked_program_is_placed_with_the_list_the_app_reads(
    fetch, tmp_path, served, archive
):
    assert fetch(served, archive=archive) == 0
    assert (tmp_path / "out" / "arm64-v8a" / "tool").read_bytes() == PROGRAM
    listed = json.loads((tmp_path / "out" / "manifest.json").read_text())
    assert listed == {"binaries": ["tool"], "abis": ["arm64-v8a"]}


@pytest.mark.parametrize(
    ("changed", "code"),
    [
        ({"sha256": "0" * 64}, 1),
        ({"url": PLACEHOLDER}, 1),
        ({"url": "https://example.com/gone"}, 1),
        ({"url": PLACEHOLDER, "refresh": True}, 0),
        ({"check_only": True}, 0),
    ],
    ids=["checksum", "placeholder", "gone", "refresh-placeholder", "check-only"],
)
def test_nothing_is_placed_that_is_unchecked_or_only_to_check(
    fetch, tmp_path, changed, code
):
    assert fetch(PROGRAM, **changed) == code
    assert not (tmp_path / "out" / "arm64-v8a" / "tool").exists()


def test_a_refresh_prints_the_new_checksum(fetch, capsys):
    assert fetch(PROGRAM, sha256="0" * 64, refresh=True) == 0
    assert hashlib.sha256(PROGRAM).hexdigest() in capsys.readouterr().out


@pytest.mark.parametrize("text", [None, "# empty\n"])
def test_a_missing_or_empty_manifest_is_an_error(tmp_path, text):
    manifest = tmp_path / "manifest.toml"
    if text is not None:
        manifest.write_text(text)
    with pytest.raises(fetch_sandbox.FetchError):
        fetch_sandbox.fetch_all(
            manifest=manifest,
            out=tmp_path / "out",
            cache=tmp_path / "cache",
            refresh=False,
            check_only=False,
        )
