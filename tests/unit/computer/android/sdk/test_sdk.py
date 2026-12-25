"""Finding an SDK, or fetching one after the user accepted its terms."""

import hashlib
import io
import sys
import zipfile

import pytest

from kohakuterrarium.computer.android.sdk import sdk as sdk_module
from kohakuterrarium.computer.android.sdk.packages import IMAGES_LIST, Host
from kohakuterrarium.computer.android.sdk.sdk import Sdk
from kohakuterrarium.computer.errors import PlaceUnavailableError
from tests.helpers.computer.android_lists import images, programs
from tests.helpers.computer.fake_android import make_sdk

HOST = Host("windows", "x64")
ENDING = ".exe" if sys.platform == "win32" else ""


def packed(*names: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name in names:
            archive.writestr(name, name)
    return out.getvalue()


ARCHIVES = {
    "emulator": packed(f"emulator/emulator{ENDING}", "emulator/lib/a"),
    "tools": packed(f"platform-tools/adb{ENDING}"),
    "image": packed("x86_64/system.img"),
}
FILES = {
    "emulator-win-10.zip": "emulator",
    "tools-win.zip": "tools",
    "x86_64.zip": "image",
}


@pytest.fixture
def google(monkeypatch, tmp_path):
    """Google's server; the list of what was asked for."""
    asked = []
    sums = {name: hashlib.sha1(data).hexdigest() for name, data in ARCHIVES.items()}

    async def fetch_text(url):
        asked.append(url)
        return images(sums) if url == IMAGES_LIST else programs(sums)

    async def fetch_file(url, target, checksum, progress):
        asked.append(url)
        data = ARCHIVES[FILES[url.rpartition("/")[2]]]
        assert hashlib.sha1(data).hexdigest() == checksum
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        progress(len(data))

    monkeypatch.setattr(sdk_module, "fetch_text", fetch_text)
    monkeypatch.setattr(sdk_module, "fetch_file", fetch_file)
    for name in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        monkeypatch.delenv(name, raising=False)
    return asked


async def test_nothing_is_fetched_before_the_terms_are_accepted(google, tmp_path):
    sdk = Sdk(tmp_path / "own", HOST)
    (licence,) = await sdk.open_licences()
    with pytest.raises(PlaceUnavailableError, match="not been accepted"):
        await sdk.get(lambda stage: None)
    await sdk.accept(["another text"])
    assert await sdk.open_licences() == [licence]
    assert not any(url.endswith(".zip") for url in google)
    assert not (tmp_path / "own").exists()


async def test_accepting_lets_everything_be_fetched_once(google, tmp_path):
    sdk, stages = Sdk(tmp_path / "own", HOST), []
    (licence,) = await sdk.open_licences()
    await sdk.accept([licence.fingerprint])
    # the note Google's own tools read
    note = tmp_path / "own" / "licenses" / "sdk-terms"
    assert licence.fingerprint in note.read_text().split()
    assert await sdk.open_licences() == []
    await sdk.get(stages.append)
    assert sdk.folder == tmp_path / "own"
    assert sdk.emulator.is_file() and sdk.adb.is_file()
    assert (sdk.own / HOST.image_folder / "system.img").is_file()
    assert not list((sdk.own / ".fetched").iterdir())
    assert "unpacking emulator" in stages
    asked = len(google)
    await sdk.get(stages.append)
    assert len(google) == asked


async def test_an_interrupted_set_up_goes_on_where_it_was(google, tmp_path):
    sdk = Sdk(tmp_path / "own", HOST)
    make_sdk(sdk.own, HOST.image_folder, ENDING)
    sdk.adb.unlink()
    await sdk.accept([one.fingerprint for one in await sdk.open_licences()])
    await sdk.get(lambda stage: None)
    assert [url for url in google if url.endswith(".zip")] == [
        "https://dl.google.com/android/repository/tools-win.zip"
    ]


async def test_the_users_sdk_is_used_and_stays(google, tmp_path, monkeypatch):
    users = make_sdk(tmp_path / "users", HOST.image_folder, ENDING)
    monkeypatch.setenv("ANDROID_HOME", str(users))
    sdk = Sdk(tmp_path / "own", HOST)
    assert sdk.folder == users and await sdk.open_licences() == []
    await sdk.get(lambda stage: None)
    sdk.delete()
    assert google == [] and sdk.adb.is_file()
    (users / HOST.image_folder / "system.img").unlink()
    assert sdk.folder is None
    with pytest.raises(PlaceUnavailableError):
        _ = sdk.adb


async def test_no_licence_for_a_computer_without_an_emulator(google, tmp_path):
    with pytest.raises(PlaceUnavailableError, match="no emulator"):
        await Sdk(tmp_path, Host("windows", "aarch64")).open_licences()
