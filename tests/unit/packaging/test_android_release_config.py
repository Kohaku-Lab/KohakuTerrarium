"""Consistency tests for Android release metadata and policy tables."""

import importlib.util
import sys
import tomllib
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class TestAndroidReleaseConfig:
    def test_desktop_pywebview_pins_stay_aligned(self):
        config = tomllib.loads(
            (_REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        )
        app_config = config["tool"]["briefcase"]["app"]["kohakuterrarium"]

        desktop_pin = next(
            requirement
            for requirement in config["project"]["optional-dependencies"]["desktop"]
            if requirement.startswith("pywebview")
        )
        launcher_pin = next(
            requirement
            for requirement in app_config["requires"]
            if requirement.startswith("pywebview")
        )

        assert desktop_pin == launcher_pin == "pywebview==6.2.1"

    def test_version_code_matches_project_version(self):
        config = tomllib.loads(
            (_REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        )
        major, minor, patch = map(int, config["project"]["version"].split("."))
        expected = f"{major}{minor:02}{patch:02}000"

        assert (
            config["tool"]["briefcase"]["app"]["kohakuterrarium"]["android"][
                "version_code"
            ]
            == expected
        )

    def test_the_app_is_built_with_the_api_its_service_uses(self):
        """``Service.onTimeout(int, int)`` exists since API 35."""
        config = tomllib.loads(
            (_REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        )
        android = config["tool"]["briefcase"]["app"]["kohakuterrarium"]["android"]
        assert int(android["target_os_version"]) >= 35

    def test_dependency_policy_tables_stay_aligned(self):
        postcreate = _load_module(
            "android_postcreate",
            _REPO_ROOT / "packaging" / "android" / "postcreate.py",
        )
        ceiling = _load_module(
            "android_check_chaquopy_ceiling",
            _REPO_ROOT / "packaging" / "android" / "check_chaquopy_ceiling.py",
        )

        assert set(postcreate._ANDROID_URL_REFS) == set(ceiling.URL_REF_PACKAGES)
        postcreate_drops = {
            name.replace("-", "_") for name in postcreate._ANDROID_DROP_PACKAGES
        }
        ceiling_drops = {name.replace("-", "_") for name in ceiling.DROPPED_PACKAGES}
        assert postcreate_drops <= ceiling_drops
