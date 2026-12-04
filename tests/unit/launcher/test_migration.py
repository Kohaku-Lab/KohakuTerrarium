"""Launcher-install detection in ``launcher.migration``."""

import sys

import pytest

from kohakuterrarium.launcher import migration as _migration
from kohakuterrarium.launcher.paths import versions_dir
from kohakuterrarium.launcher.tree_ops import write_active_pointer


@pytest.mark.parametrize("under_versions", [True, False])
def test_loaded_package_location_decides_launcher_install(
    monkeypatch, tmp_path, under_versions
):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    write_active_pointer("9.9.9")
    site = versions_dir() / "9.9.9" if under_versions else tmp_path / "elsewhere"
    package_file = site / "site-packages" / "kohakuterrarium" / "__init__.py"
    monkeypatch.setattr(sys.modules["kohakuterrarium"], "__file__", str(package_file))
    assert _migration.is_launcher_install() is under_versions
