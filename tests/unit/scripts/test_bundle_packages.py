"""``scripts/bundle_packages.py``: a build says that the package it brings is behind."""

import subprocess

import pytest

from tests.helpers.scripts import load_script

bundle_packages = load_script("scripts/bundle_packages.py")


@pytest.fixture
def repository(tmp_path):
    """Released as 4.2.0, 4.10.0 and a candidate of 5.0.0."""

    def git(*command):
        who = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        subprocess.run(["git", *who, *command], cwd=tmp_path, check=True)

    git("init", "--quiet")
    git("commit", "--quiet", "--allow-empty", "-m", "x")
    for tag in ("v4.2.0", "v4.10.0", "v5.0.0-rc.1", "nightly"):
        git("tag", tag)
    return tmp_path.as_posix()


@pytest.mark.parametrize(
    "version, behind", [("v4.2.0", True), ("v4.10.0", False), ("v4.11.0", False)]
)
def test_only_a_newer_release_is_said(repository, version, behind):
    pins = {"kt-demo": {"repository": repository, "version": version}}
    said = bundle_packages.pins_behind(pins)
    assert ["v4.10.0" in one for one in said] == [True] * behind


def test_a_repository_that_does_not_answer_is_no_failure(tmp_path):
    away = (tmp_path / "away").as_posix()
    pins = {"kt-demo": {"repository": away, "version": "v1.0.0"}}
    assert bundle_packages.pins_behind(pins) == []
