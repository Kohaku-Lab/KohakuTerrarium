"""An empty folder of installed packages for each test."""

import pytest

from kohakuterrarium.packages import locations
from kohakuterrarium.studio.catalog.packages.scan import invalidate_scan_caches


@pytest.fixture
def packages(tmp_path, monkeypatch):
    folder = tmp_path / "packages"
    folder.mkdir()
    monkeypatch.setattr(locations, "PACKAGES_DIR", folder)
    monkeypatch.setattr(locations, "PROJECT_DIR", None)
    invalidate_scan_caches()
    yield folder
    invalidate_scan_caches()
