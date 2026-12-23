import re

import pytest

from kohakuterrarium.serving.tunnel.cloudflared import release
from kohakuterrarium.serving.tunnel.cloudflared.release import FILES, RELEASE


def test_every_file_is_named_and_fingerprinted_in_full():
    for (system, _), file in FILES.items():
        assert system in file.name and file.size > 10_000_000
        assert re.fullmatch(r"[0-9a-f]{64}", file.sha256)
        archive = file.name.endswith(".tgz")
        assert bool(re.fullmatch(r"[0-9a-f]{64}", file.program_sha256)) == archive
        start = "https://github.com/cloudflare/cloudflared/releases/download/"
        assert file.url == f"{start}{RELEASE}/{file.name}"
    prints = [p for f in FILES.values() for p in (f.sha256, f.program_sha256) if p]
    assert len(set(prints)) == len(prints)


@pytest.mark.parametrize(
    "system, machine, name",
    [
        ("win32", "AMD64", "cloudflared-windows-amd64.exe"),
        ("win32", "ARM64", "cloudflared-windows-amd64.exe"),
        ("darwin", "arm64", "cloudflared-darwin-arm64.tgz"),
        ("darwin", "x86_64", "cloudflared-darwin-amd64.tgz"),
        ("linux", "x86_64", "cloudflared-linux-amd64"),
        ("linux", "aarch64", "cloudflared-linux-arm64"),
        ("linux", "armv7l", "cloudflared-linux-armhf"),
        ("linux", "riscv64", None),
        ("freebsd14", "amd64", None),
    ],
)
def test_the_file_for_a_computer(monkeypatch, system, machine, name):
    monkeypatch.setattr(release, "is_mobile_profile", lambda: False)
    monkeypatch.setattr(release.sys, "platform", system)
    monkeypatch.setattr(release.platform, "machine", lambda: machine)
    file = release.file_for_this_computer()
    assert (file.name if file else None) == name
    monkeypatch.setattr(release, "is_mobile_profile", lambda: True)
    assert release.file_for_this_computer() is None
