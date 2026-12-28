"""The packages inside a build follow KT through its versions, and what the user made their
own stays."""

import json
import os
import shutil

import pytest
from packaging.version import Version

from kohakuterrarium.packages import bundled, locations
from kohakuterrarium.packages.install import install_package
from kohakuterrarium.packages.installed import newer
from kohakuterrarium.packages.installed.record import untried_note
from kohakuterrarium.packages.locations import differs_from_build, get_package_root
from kohakuterrarium.packages.marketplace import marketplace

PIN = {"repository": "https://example.com/kt-demo", "commit": "ab"}


class Builds:
    """KT of different versions on one computer, each with its own kt-demo."""

    def __init__(self, root, patch):
        self.root, self.patch, self.build = root, patch, None

    def start(self, kt: str) -> list[str]:
        """What a start of ``kt`` renews; it brings kt-demo of the same first number."""
        self.build = self.root / kt
        major = int(kt[0])
        if not self.build.is_dir():
            package = self.root / f"packed-{kt}"
            package.mkdir()
            manifest = (
                f"name: kt-demo\nversion: {kt}\n"
                f'framework: ">={major}.0.0,<{major + 1}.0.0"\n'
            )
            (package / "kohaku.yaml").write_text(manifest)
            shutil.make_archive(str(self.build / "kt-demo"), "zip", package)
            pins = {"kt-demo": {**PIN, "version": f"v{kt}"}}
            (self.build / "index.json").write_text(json.dumps(pins))
        self.patch.setattr(locations, "BUNDLE", self.build)
        now = Version(kt)
        self.patch.setattr(marketplace, "_current_framework_version", lambda: now)
        return bundled.renew_bundled() if differs_from_build() else []

    def here(self) -> str:
        root = get_package_root("kt-demo")
        return "" if root is None else (root / "kohaku.yaml").read_text().split()[3]


@pytest.fixture
def builds(tmp_path, monkeypatch):
    return Builds(tmp_path, monkeypatch)


def test_a_copy_nobody_changed_follows_kt_to_the_newer_one_and_back(builds):
    builds.start("2.2.0")
    bundled.ensure_bundled("kt-demo")
    assert builds.start("2.2.0") == []
    assert builds.start("3.0.0") == ["kt-demo"]
    assert (builds.here(), bundled.is_as_brought("kt-demo")) == ("3.0.0", True)
    assert builds.start("3.0.0") == []

    assert bundled.fit_bundled_to("3.0.1") == []
    assert bundled.fit_bundled_to("2.2.0") == ["kt-demo"]
    assert (builds.here(), bundled.is_as_brought("kt-demo")) == ("2.2.0", True)
    assert builds.start("2.2.0") == []
    assert builds.start("3.0.0") == ["kt-demo"]
    assert builds.here() == "3.0.0"


def test_only_a_copy_that_no_build_renews_is_told_as_untried(builds, monkeypatch):
    builds.start("2.2.0")
    bundled.ensure_bundled("kt-demo")
    monkeypatch.setattr(bundled, "renew_bundled", list)
    builds.start("3.0.0")
    assert (builds.here(), untried_note("kt-demo")) == ("2.2.0", "")
    monkeypatch.setattr(locations, "BUNDLE", builds.root / "none")
    assert "kt-demo" in untried_note("kt-demo")


def test_going_back_without_a_copy_that_fits_takes_it_out_until_kt_is_newer(builds):
    builds.start("3.0.0")
    bundled.ensure_bundled("kt-demo")
    assert bundled.fit_bundled_to("2.2.0") == ["kt-demo"]
    assert builds.here() == ""
    assert builds.start("3.0.0") == ["kt-demo"]
    assert builds.here() == "3.0.0"
    assert not differs_from_build()


def test_one_the_user_puts_there_while_it_is_away_is_theirs(builds, tmp_path):
    builds.start("3.0.0")
    bundled.ensure_bundled("kt-demo")
    bundled.fit_bundled_to("2.2.0")
    source = tmp_path / "kt-demo"
    source.mkdir()
    (source / "kohaku.yaml").write_text("name: kt-demo\nversion: 0.9.0\n")
    install_package(str(source))
    assert builds.start("3.0.0") == []
    assert builds.here() == "0.9.0"
    shutil.rmtree(get_package_root("kt-demo"))
    assert builds.start("3.0.0") == []
    assert builds.here() == ""


def test_a_package_the_user_took_out_does_not_come_back(builds):
    builds.start("2.2.0")
    bundled.ensure_bundled("kt-demo")
    shutil.rmtree(get_package_root("kt-demo"))
    assert builds.start("3.0.0") == []
    assert builds.here() == ""


def _changed(root, _tmp_path):
    (root / "mine.txt").write_text("mine")


def _with_history(root, _tmp_path):
    (root / ".git").mkdir()


def _linked(root, tmp_path):
    source = tmp_path / "source"
    os.rename(root, source)
    (source / ".kt_install_info.json").unlink()
    install_package(str(source), editable=True)


def _own_install(root, tmp_path):
    source = tmp_path / "kt-demo"
    shutil.copytree(root, source)
    (source / ".kt_install_info.json").unlink()
    install_package(str(source))


@pytest.mark.parametrize("own", [_changed, _with_history, _linked, _own_install])
def test_what_the_user_made_their_own_stays_and_the_newer_one_is_told(
    builds, tmp_path, own
):
    builds.start("2.2.0")
    bundled.ensure_bundled("kt-demo")
    own(get_package_root("kt-demo"), tmp_path)
    assert builds.start("3.0.0") == []
    assert builds.here() == "2.2.0"
    assert newer.newer_packages()["kt-demo"].version == "3.0.0"
    assert bool(untried_note("kt-demo")) == (own is not _linked)
    assert bundled.fit_bundled_to("1.0.0") == []
    assert builds.here() == "2.2.0"


def test_a_damaged_newer_one_leaves_the_copy_that_works(builds):
    builds.start("2.2.0")
    bundled.ensure_bundled("kt-demo")
    builds.start("2.2.0")
    (builds.root / "3.0.0").mkdir()
    pins = {"kt-demo": {**PIN, "version": "v3.0.0"}}
    (builds.root / "3.0.0" / "index.json").write_text(json.dumps(pins))
    (builds.root / "3.0.0" / "kt-demo.zip").write_bytes(b"PK cut off")
    assert builds.start("3.0.0") == []
    assert (builds.here(), bundled.is_as_brought("kt-demo")) == ("2.2.0", True)
