"""PyAV brings FFmpeg with parts under the GPL: a user may have it, KT does not hand it on."""

import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
EXTRAS = ("full", "desktop", "ktui", "keychain")
# What the release archives and the desktop apps are built with.
BUILDS = (
    "scripts/build_release_tree.py",
    "packaging/desktop/stage_runtime.py",
    "packaging/terminal/build_runtime.py",
    "packaging/terminal/build_portable.py",
    "packaging/linux/build_packages.py",
    "packaging/android/postcreate.py",
    ".github/workflows/release.yml",
    ".github/workflows/android.yml",
)


def _names(requirements) -> set[str]:
    return {re.split(r"[^\w.-]", one.strip().lower())[0] for one in requirements}


def _all_requires(table) -> list[str]:
    if not isinstance(table, dict):
        return []
    inside = [one for value in table.values() for one in _all_requires(value)]
    return [*table.get("requires", []), *inside]


def test_nothing_that_is_packaged_asks_for_it():
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    project, apps = config["project"], config["tool"]["briefcase"]
    extras = project["optional-dependencies"]
    assert _names(extras["media"]) == {"av"}
    packaged = {
        "the wheel": project["dependencies"],
        "the apps": _all_requires(apps),
        **{extra: extras[extra] for extra in EXTRAS if extra in extras},
    }
    for name, requirements in packaged.items():
        assert not _names(requirements) & {"av", "pyav"}, name
        assert not [one for one in requirements if "media" in one], name


@pytest.mark.parametrize("path", BUILDS)
def test_no_build_adds_it(path):
    text = (ROOT / path).read_text(encoding="utf-8")
    asked = re.findall(r"--extras[ =]+(\S+)|\[([a-z,-]+)\]", text)
    assert not any("media" in part.split(",") for one in asked for part in one)
    assert not re.search(r"""["'\s](av|pyav)(["'\s]|[<>=~!]=)""", text, re.I)
