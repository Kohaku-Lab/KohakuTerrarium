"""Unit tests for ``scripts/set_pyproject_version.py`` — the version source of truth.

The nightly version used to be a literal in ``nightly.yml``. It drifted behind
``pyproject.toml`` and, being a dev release of the *current* version, sorted
below the release it was cut after — so ``pip install --pre`` never saw it as
an upgrade. It also carried a ``+local`` segment, which PyPI rejects outright.
"""

import importlib.util
import subprocess
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from packaging.version import Version

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "set_pyproject_version.py"

spec = importlib.util.spec_from_file_location("set_pyproject_version", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class TestNightlyVersion:
    @pytest.mark.parametrize(
        "current,expected_core",
        [("2.1.1", "2.1.2"), ("2.0.0", "2.0.1"), ("10.4.9", "10.4.10")],
    )
    def test_bumps_the_smallest_digit(self, current, expected_core):
        assert mod.nightly(current).startswith(f"{expected_core}.dev")

    def test_sorts_above_the_release_it_follows(
        self,
    ):
        # The whole point: a nightly cut after 2.1.1 must be an upgrade from it.
        assert Version(mod.nightly("2.1.1")) > Version("2.1.1")

    def test_sorts_below_the_release_it_anticipates(self):
        assert Version(mod.nightly("2.1.1")) < Version("2.1.2")

    def test_carries_no_local_segment(self):
        # PyPI rejects local versions; that was the only thing keeping
        # nightlies off PyPI.
        assert "+" not in mod.nightly("2.1.1")

    def test_stamp_is_utc_and_monotonic(self):
        a, b = mod.nightly("2.1.1"), mod.nightly("2.1.1")
        assert Version(a) <= Version(b)

    def test_stamp_is_the_utc_date_only(self):
        # Short and PyPI-friendly, and identical to the nightly-YYYYmmdd
        # release tag so a version names the tag it shipped under.
        today = datetime.now(timezone.utc).strftime("%Y%m%d")
        assert mod.nightly("2.1.1") == f"2.1.2.dev{today}"

    def test_rejects_an_unparseable_version(self):
        with pytest.raises(SystemExit):
            mod.nightly("not-a-version")


def _package_beside(pyproject: Path) -> Path:
    """The package's ``__init__.py`` of the checkout that ``pyproject`` stands in."""
    init = pyproject.parent / mod.INIT_PY
    init.parent.mkdir(parents=True)
    init.write_text('"""KT."""\n\n__version__ = "1.2.3"\n')
    return init


class TestReadAndWrite:
    def test_read_returns_the_project_version(self):
        assert Version(mod.read())

    def test_write_round_trips(self, tmp_path, monkeypatch):
        fake = tmp_path / "pyproject.toml"
        fake.write_text(
            '[project]\nversion = "1.2.3"\n\n[tool.briefcase]\nversion = "1.2.3"\n'
        )
        init = _package_beside(fake)
        monkeypatch.setattr(mod, "PYPROJECT", fake)
        assert mod.read() == "1.2.3"
        mod.patch("9.9.9.dev1")
        # Both the project and briefcase fields move; briefcase reads its own.
        assert fake.read_text().count('version = "9.9.9.dev1"') == 2
        assert mod.read() == "9.9.9.dev1"
        # What the server and the lab tell about themselves.
        assert init.read_text() == '"""KT."""\n\n__version__ = "9.9.9.dev1"\n'


def _main(monkeypatch, *args) -> int:
    monkeypatch.setattr(mod.sys, "argv", ["set_pyproject_version.py", *args])
    return mod.main()


class TestAndroidVersionCode:
    """A nightly installs over the release it follows and under the next one."""

    RELEASED = date(2026, 12, 18)

    def test_release_code_matches_the_release_bump_script(self):
        assert mod.android_version_code("2.2.7") == "20207000"
        assert mod.android_version_code("10.4.9") == "100409000"

    def test_nightly_sits_between_its_two_releases(self):
        first = int(mod.android_version_code("2.2.8.dev20261218", self.RELEASED))
        later = int(mod.android_version_code("2.2.8.dev20261220", self.RELEASED))
        assert first == 20207001
        assert later == 20207003
        assert int(mod.android_version_code("2.2.7")) < first < later
        assert later < int(mod.android_version_code("2.2.8"))

    def test_nightly_codes_keep_rising_across_a_new_year(self):
        december = mod.android_version_code("2.2.8.dev20261231", self.RELEASED)
        january = mod.android_version_code("2.2.8.dev20270101", self.RELEASED)
        assert int(january) == int(december) + 1

    def test_the_last_slot_is_usable_and_the_next_day_is_refused(self):
        last = self.RELEASED + timedelta(days=998)
        assert mod.android_version_code(
            f"2.2.8.dev{last:%Y%m%d}", self.RELEASED
        ).endswith("999")
        over = self.RELEASED + timedelta(days=999)
        with pytest.raises(SystemExit):
            mod.android_version_code(f"2.2.8.dev{over:%Y%m%d}", self.RELEASED)

    @pytest.mark.parametrize(
        "version,released",
        [
            ("2.2.8.dev20261217", date(2026, 12, 18)),  # dated before its release
            ("2.3.0.dev20261220", date(2026, 12, 18)),  # follows no patch release
            ("2.2.8.dev20261220", None),
            ("2.2.8rc1", None),
            ("2.2.8.dev5", date(2026, 12, 18)),
        ],
    )
    def test_refuses_a_version_it_cannot_order(self, version, released):
        with pytest.raises(SystemExit):
            mod.android_version_code(version, released)

    def test_android_stamps_the_version_and_its_code(self, tmp_path, monkeypatch):
        fake = tmp_path / "pyproject.toml"
        fake.write_text(
            'version = "2.2.7"\n[tool.x]\nversion = "2.2.7"\n'
            'version_code = "20207000"\n',
            encoding="utf-8",
        )
        _package_beside(fake)
        monkeypatch.setattr(mod, "PYPROJECT", fake)
        monkeypatch.setattr(mod, "release_date", lambda version: self.RELEASED)
        assert _main(monkeypatch, "android", "2.2.8.dev20261220") == 0
        text = fake.read_text(encoding="utf-8")
        assert text.count('version = "2.2.8.dev20261220"') == 2
        assert 'version_code = "20207003"' in text

    def test_release_date_reads_the_tag_of_the_previous_patch(self, monkeypatch):
        asked = []

        def run(cmd, **kwargs):
            asked.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, stdout="2026-12-18\n")

        monkeypatch.setattr(mod.subprocess, "run", run)
        assert mod.release_date("2.2.8.dev20261220") == self.RELEASED
        assert "v2.2.7" in asked[0]
        assert mod.release_date("2.2.8") is None

    def test_a_missing_release_tag_stops_the_build(self, monkeypatch):
        monkeypatch.setattr(
            mod.subprocess,
            "run",
            lambda cmd, **kwargs: subprocess.CompletedProcess(cmd, 128, stdout=""),
        )
        with pytest.raises(SystemExit):
            mod.release_date("2.2.8.dev20261220")
