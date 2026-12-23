"""A computer whose emulator and ADB server are :class:`FakeAndroid`."""

import os
import sys

import pytest

from kohakuterrarium.computer.android import place as place_module
from kohakuterrarium.computer.android.hand import program
from kohakuterrarium.computer.android.phone import adb, running
from kohakuterrarium.computer.android.place import AndroidPlace
from kohakuterrarium.computer.android.sdk.packages import Host
from kohakuterrarium.computer.android.sdk.sdk import Sdk
from tests.helpers.fake_android import FakeAndroid, make_sdk

HOST = Host("windows", "x64")
ENDING = ".exe" if sys.platform == "win32" else ""


@pytest.fixture
async def android(monkeypatch, tmp_path):
    """The two programs; ``~`` holds the word their console asks for."""
    home = tmp_path / "home"
    home.mkdir()
    (home / ".emulator_console_auth_token").write_text("secret\n", "utf-8")
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setitem(os.environ, name, str(home))
    for name in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        monkeypatch.delenv(name, raising=False)
    fake = FakeAndroid(tmp_path / "android" / "phones")
    # each process that runs tests has ports of its own
    first = 20_000 + 200 * int(os.environ.get("PYTEST_XDIST_WORKER", "gw0")[2:])
    monkeypatch.setattr(running, "PORTS", range(first, first + 100, 2))
    monkeypatch.setattr(adb.Program, "start", fake.start)
    monkeypatch.setattr(running, "ASK_EVERY_S", 0.01)
    monkeypatch.setattr(running, "SLEEP_S", 5.0)
    monkeypatch.setattr(place_module, "SETTLE_S", 0.0)

    async def fetch(url, target, checksum, progress=None):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"hand")

    monkeypatch.setattr(program, "fetch_file", fetch)
    yield fake
    fake.end()


@pytest.fixture
def place(android, tmp_path):
    """An ``AndroidPlace`` with Google's programs, not set up yet."""
    sdk = make_sdk(tmp_path / "sdk", HOST.image_folder, ENDING)
    return AndroidPlace(tmp_path / "android", Sdk(sdk, HOST), lambda: "")
