"""The settings of the Drives: one file, two writers, and what is made of it."""

import errno
import os
import subprocess
import sys
import threading
import time

import pytest

from kohakuterrarium.studio.catalog import drive_registrations as cat
from kohakuterrarium.studio.identity.drive_settings import io as ds_io
from kohakuterrarium.studio.identity.drive_settings import settings as ds
from kohakuterrarium.studio.identity.drive_settings.settings import (
    DriveSettings,
    RegistrationSetting,
)
from kohakuterrarium.terrarium.drive.config import DriveRuntimeConfig
from kohakuterrarium.terrarium.drive.errors import (
    DriveRegistrationNotFoundError,
    DriveSettingsConflictError,
    DriveValidationError,
)
from kohakuterrarium.terrarium.drive.registration.registration import (
    DriveRegistrationDescriptor,
)
from kohakuterrarium.utils.config_dir import config_dir

# Another process that holds the lock, waits for a word, then writes and lets go.
_LOCK_HOLDER_SRC = """
import os, time
from pathlib import Path
from kohakuterrarium.studio.identity.drive_settings import settings as ds
from kohakuterrarium.studio.identity.drive_settings import io as ds_io
from kohakuterrarium.terrarium.drive.config import DriveRuntimeConfig
from kohakuterrarium.utils.file.lock import FileLock

held = Path(os.environ["KT_LOCKHOLD_HELD"])
go = Path(os.environ["KT_LOCKHOLD_GO"])
path = ds.drive_settings_path()
lock = FileLock(str(ds_io._save_lock_path(path)))
lock.acquire()
held.write_text("1", encoding="utf-8")
deadline = time.monotonic() + 60
while not go.exists() and time.monotonic() < deadline:
    time.sleep(0.02)
different = ds.DriveSettings(
    runtime=DriveRuntimeConfig(enabled=False), registrations={}
)
ds._atomic_write(path, ds._serialize(different))
lock.release()
"""


def _wait_until(predicate, timeout: float) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError("condition not met within timeout")


def _settings(enabled=True, **regs) -> DriveSettings:
    registrations = regs or {"generic": RegistrationSetting(enabled=True)}
    return DriveSettings(
        runtime=DriveRuntimeConfig(enabled=enabled), registrations=registrations
    )


class _CfgReg:
    """A registration of a package, with one option."""

    name = "cfg"
    kind = "cfg"
    schema_version = 1

    def __init__(self):
        self.mode = "default"

    def descriptor(self):
        return DriveRegistrationDescriptor(
            name="cfg",
            kind="cfg",
            schema_version=1,
            option_defaults={"mode": "default"},
            option_schema={"mode": {"type": "str", "choices": ["default", "fast"]}},
        )

    def configure(self, options):
        self.mode = options["mode"]


def _patch_cfg_package(monkeypatch):
    monkeypatch.setattr(
        cat,
        "list_packages",
        lambda: [
            {
                "name": "kt-biome",
                "drive_registrations": [
                    {
                        "name": "cfg",
                        "kind": "cfg",
                        "module": __name__,
                        "class": "_CfgReg",
                        "option_defaults": {"mode": "default"},
                        "option_schema": {
                            "mode": {"type": "str", "choices": ["default", "fast"]}
                        },
                    }
                ],
            }
        ],
    )


def test_on_a_full_disk_the_defaults_are_used(monkeypatch):
    """The first account that comes needs them, also only to see the security check."""
    full = OSError(errno.ENOSPC, "No space left on device")

    def no_room(*_args, **_options):
        raise full

    monkeypatch.setattr(ds_io.tempfile, "mkstemp", no_room)
    assert ds.load_settings() == ds.default_settings()
    assert not ds.drive_settings_path().exists()


def test_what_a_file_leaves_out_is_the_default():
    ds.drive_settings_path().write_text("runtime: {max_active_per_creature: 4}")
    runtime = ds.load_settings().runtime
    assert (runtime.enabled, runtime.max_active_per_creature) == (True, 4)
    assert ds.load_settings().enabled_registration_names() == ["generic", "goal"]


class TestTwoWriters:
    @staticmethod
    def _write(tag: str, expected: str, outcomes: list[str]) -> None:
        options = {"tag": tag}
        candidate = _settings(
            generic=RegistrationSetting(enabled=True, options=options)
        )
        try:
            ds.save_settings(candidate, expected_revision=expected)
            outcomes.append("ok")
        except DriveSettingsConflictError:
            outcomes.append("conflict")

    def test_of_two_at_once_one_wins(self):
        first = ds.save_settings(_settings())
        barrier = threading.Barrier(2)
        outcomes: list[str] = []

        def writer(tag: str) -> None:
            barrier.wait()
            self._write(tag, first.revision, outcomes)

        threads = [threading.Thread(target=writer, args=(tag,)) for tag in "ab"]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert sorted(outcomes) == ["conflict", "ok"]
        assert list(config_dir().glob("*.kt-tmp")) == []

    def test_another_process_is_waited_for(self, monkeypatch):
        first = ds.save_settings(_settings())
        held, go = config_dir() / "held.signal", config_dir() / "go.signal"
        env = {
            **os.environ,
            "KT_LOCKHOLD_HELD": str(held),
            "KT_LOCKHOLD_GO": str(go),
        }
        other = subprocess.Popen([sys.executable, "-c", _LOCK_HOLDER_SRC], env=env)
        try:
            _wait_until(held.exists, timeout=30.0)
            # Held: a writer that waits only shortly gives up and says so.
            with monkeypatch.context() as patched:
                patched.setattr(ds_io, "_SAVE_LOCK_TIMEOUT_S", 0.05)
                with pytest.raises(DriveSettingsConflictError, match="locked"):
                    ds.save_settings(_settings())
            outcomes: list[str] = []
            waiting = threading.Thread(
                target=self._write, args=("x", first.revision, outcomes)
            )
            waiting.start()
            go.write_text("1", encoding="utf-8")
            waiting.join(timeout=30.0)
            assert outcomes == ["conflict"]
            assert ds.load_settings().runtime.enabled is False
        finally:
            go.write_text("1", encoding="utf-8")
            other.wait(timeout=30)


@pytest.mark.parametrize(
    "text",
    [
        "runtime: {enabled: 'yes'}",
        "registrations: {goal: {unconditional_wake: 'false'}}",
        "{schema_version: 999, runtime: {enabled: false}}",
    ],
)
def test_a_file_that_cannot_be_read_is_told_and_stays(text):
    path = ds.drive_settings_path()
    path.write_text(text, encoding="utf-8")
    with pytest.raises(DriveValidationError):
        ds.load_settings()
    status = ds.settings_status()
    assert status["parse_error"] and status["runtime"] is None
    assert path.read_text(encoding="utf-8") == text


@pytest.mark.parametrize(
    "registrations, error",
    [
        ({"generic": RegistrationSetting(enabled=False)}, DriveValidationError),
        ({"nope": RegistrationSetting(enabled=True)}, DriveRegistrationNotFoundError),
        (
            {"cfg": RegistrationSetting(enabled=True, options={"mode": "warp"})},
            DriveValidationError,
        ),
    ],
)
def test_settings_that_cannot_run_switch_the_drives_off_at_a_start(
    monkeypatch, registrations, error
):
    _patch_cfg_package(monkeypatch)
    ds.save_settings(_settings(**registrations))
    with pytest.raises(error):
        ds.resolve_drive_kwargs(strict=True)
    kwargs = ds.resolve_drive_kwargs()
    assert kwargs["drive_config"] == DriveRuntimeConfig(enabled=False)
    assert kwargs["drive_registrations"] == ()


def test_an_option_reaches_the_registration(monkeypatch):
    _patch_cfg_package(monkeypatch)
    fast = RegistrationSetting(enabled=True, options={"mode": "fast"})
    ds.save_settings(_settings(cfg=fast))
    [registration] = ds.resolve_runtime().registrations
    assert (registration.name, registration.mode) == ("cfg", "fast")
    rows = {row["name"]: row for row in ds.settings_status()["registrations"]}
    assert rows["cfg"]["effective_options"] == {"mode": "fast"}
