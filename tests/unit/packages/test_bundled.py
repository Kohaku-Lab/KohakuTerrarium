"""A package inside the build becomes an ordinary installed one."""

import json
import shutil

import pytest

from kohakuterrarium.errors import PackageError
from kohakuterrarium.packages import bundled, locations
from kohakuterrarium.packages.install import install_package, update_package
from kohakuterrarium.packages.installed.record import can_update
from kohakuterrarium.packages.locations import get_package_root
from kohakuterrarium.packages.marketplace import marketplace

PIN = {"repository": "https://example.com/kt-demo", "version": "v1.0.0", "commit": "ab"}


@pytest.fixture
def bundle(tmp_path, monkeypatch):
    root = tmp_path / "bundled_packages"
    package = tmp_path / "packed" / "kt-demo"
    (package / "creatures").mkdir(parents=True)
    (package / "kohaku.yaml").write_text("name: kt-demo\nversion: 1.0.0\n")
    shutil.make_archive(str(root / "kt-demo"), "zip", package)
    (root / "index.json").write_text(json.dumps({"kt-demo": PIN}))
    monkeypatch.setattr(locations, "BUNDLE", root)
    return root


def test_it_is_copied_once_and_the_users_own_copy_wins(bundle):
    assert get_package_root("kt-demo") is None
    assert bundled.ensure_bundled("kt-demo")
    root = get_package_root("kt-demo")
    assert (root / "creatures").is_dir()
    (root / "mine.txt").write_text("kept")
    assert bundled.ensure_bundled("kt-demo")
    assert (root / "mine.txt").read_text() == "kept"
    assert not list(root.parent.glob("*.tmp-*"))


def test_it_is_as_kt_brought_it_until_somebody_changes_it(bundle, tmp_path):
    bundled.ensure_bundled("kt-demo")
    root = get_package_root("kt-demo")
    (root / "creatures" / "__pycache__").mkdir()
    (root / "creatures" / "__pycache__" / "x.pyc").write_bytes(b"made by running it")
    assert bundled.is_as_brought("kt-demo")
    (root / "creatures" / "tool.py").write_text("print()")
    assert not bundled.is_as_brought("kt-demo")
    source = tmp_path / "kt-demo"
    source.mkdir()
    (source / "kohaku.yaml").write_text("name: kt-demo\nversion: 1.0.0\n")
    install_package(str(source))
    assert not bundled.is_as_brought("kt-demo"), "installed over it by the user"


def test_a_build_without_the_package_says_so(bundle):
    assert not bundled.ensure_bundled("kt-other")
    assert bundled.bundled("kt-other") is None


def test_a_damaged_archive_leaves_nothing_half_installed(bundle):
    (bundle / "kt-demo.zip").write_bytes(b"PK cut off")
    with pytest.raises(PackageError, match="kt-demo"):
        bundled.ensure_bundled("kt-demo")
    assert get_package_root("kt-demo") is None


def test_it_updates_from_the_marketplace(bundle, monkeypatch):
    bundled.ensure_bundled("kt-demo")
    asked = []

    def resolve(spec, **_):
        asked.append(spec)
        raise marketplace.MarketplaceNotFoundError("offline")

    monkeypatch.setattr(marketplace, "resolve_sync", resolve)
    assert can_update(get_package_root("kt-demo"))
    with pytest.raises(Exception, match="Could not resolve"):
        update_package("kt-demo")
    assert asked == ["@kt-demo"]
