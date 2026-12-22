"""Regression tests for the suite-level real-config pollution guard."""

import builtins
import io
import os
from pathlib import Path

import pytest

from kohakuterrarium.llm.profiles.api_keys import PROVIDER_KEY_MAP, get_api_key
from tests.helpers import real_config_guard


def _assert_no_real_config_leaks(
    before: dict[str, real_config_guard.Stamp],
    after: dict[str, real_config_guard.Stamp],
) -> None:
    leaks = real_config_guard.find_leaks(before, after)
    daemon = real_config_guard.running_daemon_pid()
    if leaks and daemon is not None:
        pytest.skip(
            f"a KohakuTerrarium daemon is running (pid {daemon}); its writes to "
            "the real config dir cannot be distinguished from a test leak. "
            "Stop it and re-run to make this guard meaningful. Saw:\n"
            + "\n".join(leaks)
        )
    assert not leaks, (
        "tests wrote to the operator's real ~/.kohakuterrarium/ — every "
        "save path must resolve through KT_CONFIG_DIR (the conftest "
        "autouse fixture redirects to tmp_path).  Leaks:\n" + "\n".join(leaks)
    )


@pytest.fixture
def config_dir(tmp_path, monkeypatch):
    root = tmp_path / "config"
    for name in ("settings.json", "sessions/s.kohakutr", "packages/a/kohaku.yaml"):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(b"before")
        # Older than any clock tick, as the operator's files are.
        os.utime(root / name, (1_000_000_000, 1_000_000_000))
    monkeypatch.setattr(real_config_guard, "REAL_CONFIG_DIR", root)
    return root


def test_a_snapshot_opens_no_file(config_dir, monkeypatch):
    for name in ("run/web.pid", "sessions/mirror/m.kohakutr", "a/__pycache__/x.pyc"):
        (config_dir / name).parent.mkdir(parents=True, exist_ok=True)
        (config_dir / name).write_bytes(b"runtime state")

    def refuse(*args, **kwargs):
        raise AssertionError("the guard opened a file")

    with monkeypatch.context() as patch:
        for owner, name in ((io, "open"), (builtins, "open"), (os, "open")):
            patch.setattr(owner, name, refuse)
        snapshot = real_config_guard.snapshot()
    assert {Path(p).relative_to(config_dir).as_posix() for p in snapshot} == {
        "settings.json",
        "sessions/s.kohakutr",
        "packages/a/kohaku.yaml",
    }
    assert snapshot[str(config_dir / "sessions" / "s.kohakutr")] is None


def test_new_deleted_and_rewritten_files_are_leaks(config_dir):
    settings = config_dir / "settings.json"
    manifest = config_dir / "packages" / "a" / "kohaku.yaml"
    session = config_dir / "sessions" / "s.kohakutr"
    before = real_config_guard.snapshot()
    _assert_no_real_config_leaks(before, real_config_guard.snapshot())

    # A running KT appends to its sessions; only new and deleted ones count.
    session.write_bytes(b"one more turn")
    assert real_config_guard.find_leaks(before, real_config_guard.snapshot()) == []

    settings.write_bytes(b"after!")
    assert settings.stat().st_size == len(b"before")
    manifest.unlink()
    session.unlink()
    (config_dir / "sessions" / "new.kohakutr").write_bytes(b"new")
    (config_dir / "new.json").write_bytes(b"new")
    leaks = real_config_guard.find_leaks(before, real_config_guard.snapshot())
    assert sorted(leaks) == sorted(
        [
            f"WRITTEN: {settings}",
            f"DELETED: {manifest}",
            f"DELETED: {session}",
            f"NEW: {config_dir / 'sessions' / 'new.kohakutr'}",
            f"NEW: {config_dir / 'new.json'}",
        ]
    )
    with pytest.raises(AssertionError, match="WRITTEN:"):
        _assert_no_real_config_leaks(before, real_config_guard.snapshot())


def test_sidecars_are_runtime_state_but_the_store_itself_is_not():
    base = real_config_guard.REAL_CONFIG_DIR / "sessions" / "s.kohakutr"
    assert not real_config_guard.is_runtime_state(base)
    for suffix in real_config_guard.SIDECAR_SUFFIXES:
        assert real_config_guard.is_runtime_state(Path(str(base) + suffix)), suffix


def test_daemon_probe_ignores_a_missing_or_dead_pid(tmp_path, monkeypatch):
    assert real_config_guard.running_daemon_pid(tmp_path) is None

    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / "web.pid").write_text("not-a-pid")
    assert real_config_guard.running_daemon_pid(tmp_path) is None

    (run_dir / "web.pid").write_text(str(os.getpid()))
    assert real_config_guard.running_daemon_pid(tmp_path) == os.getpid()

    monkeypatch.setattr(real_config_guard, "pid_alive", lambda pid: False)
    (run_dir / "web.pid").write_text("999999")
    assert real_config_guard.running_daemon_pid(tmp_path) is None


async def test_a_test_cannot_start_a_real_provider_login():
    from kohakuterrarium.llm.codex import auth as codex_auth

    with pytest.raises(AssertionError, match="real provider login"):
        await codex_auth.oauth_login()


def test_operator_provider_keys_are_not_visible_to_tests():
    inherited = [name for name in PROVIDER_KEY_MAP.values() if name in os.environ]
    assert inherited == []
    for provider in PROVIDER_KEY_MAP:
        assert get_api_key(provider) == ""
