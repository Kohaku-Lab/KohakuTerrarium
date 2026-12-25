"""Reading Google's lists: which files, and under which terms."""

import hashlib

import pytest

from kohakuterrarium.computer.android.sdk.packages import Host, needed, this_host
from kohakuterrarium.computer.errors import PlaceUnavailableError
from tests.helpers.computer.android_lists import IMAGES, PROGRAMS, TERMS

WINDOWS = Host("windows", "x64")
LISTS = (PROGRAMS, IMAGES)


def test_the_newest_stable_files_for_this_computer():
    found = needed(PROGRAMS, IMAGES, WINDOWS)
    urls = [file.url.rpartition("/")[2] for file in found.files]
    assert urls == ["emulator-win-10.zip", "tools-win.zip", "x86_64.zip"]
    assert found.files[0].url.startswith("https://dl.google.com/android/repository/")
    assert "/sys-img/android/" in found.files[2].url
    assert found.files[2].folder == "system-images/android-36/default"
    assert found.size == 100 + 20 + 300
    mac = needed(PROGRAMS, IMAGES, Host("macosx", "aarch64"))
    assert mac.files[0].url.endswith("emulator-mac-arm.zip")
    assert mac.files[2].url.endswith("arm64.zip")


def test_the_terms_come_once_with_googles_own_fingerprint():
    (licence,) = needed(PROGRAMS, IMAGES, WINDOWS).licences
    assert (licence.id, licence.text) == ("sdk-terms", TERMS.strip())
    # the lines of a paragraph joined, without the spaces before them
    plain = b"Terms\n\n1. One line and its rest.\n\n2. Two"
    assert licence.fingerprint == hashlib.sha1(plain).hexdigest()


def test_a_part_that_is_not_offered_is_named():
    with pytest.raises(PlaceUnavailableError, match="no emulator"):
        needed(PROGRAMS, IMAGES, Host("linux", "aarch64"))
    with pytest.raises(PlaceUnavailableError, match="lacks the licence sdk-terms"):
        needed(*(one.replace('id="sdk-terms"', 'id="x"') for one in LISTS), WINDOWS)


def test_which_computers_there_is_an_emulator_for(monkeypatch):
    assert WINDOWS.supported and not Host("windows", "aarch64").supported
    monkeypatch.setattr("platform.machine", lambda: "AMD64")
    assert this_host().processor == "x64"
