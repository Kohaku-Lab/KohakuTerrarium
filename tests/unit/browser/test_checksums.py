"""The checksums of Chromium belong to the Playwright that KT fetches."""

import re

from kohakuterrarium.browser.program import wheels

FOLDERS = {
    "linux-amd64": "linux64",
    "linux-arm64": "linux-arm64",
    "mac-amd64": "mac-x64",
    "mac-arm64": "mac-arm64",
    "win-amd64": "win64",
    "win-arm64": "win64",
}


def test_every_system_has_a_chromium_that_a_mirror_can_be_checked_by():
    """Playwright is moved on by hand, and Chromium comes from no mirror any more."""
    assert wheels.CHROMIUM_OF == wheels.VERSION, "run scripts/browser_wheels.py"
    found = {path.split("/")[1]: path for path in wheels.CHROMIUM}
    assert {FOLDERS[system] for system in wheels.PLAYWRIGHT} == set(found)
    assert len({path.split("/")[0] for path in wheels.CHROMIUM}) == 1
    assert all(re.fullmatch("[0-9a-f]{64}", one) for one in wheels.CHROMIUM.values())
