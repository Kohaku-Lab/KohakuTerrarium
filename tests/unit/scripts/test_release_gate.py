"""Nothing is published before every build of the release has succeeded."""

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
WORKFLOWS = ROOT / ".github" / "workflows"
JOBS = yaml.safe_load((WORKFLOWS / "release.yml").read_text(encoding="utf-8"))["jobs"]
BUILDS = {
    "build-wheel",
    "build-release-tree",
    "build-terminal-runtime",
    "build-desktop-tauri",
}
PUBLISHERS = {
    "build-docker",
    "publish-pypi",
    "publish-channel-manifests",
    "github-release",
    "build-android-nightly",
}


def _needs(name: str) -> set[str]:
    """Every job that must succeed before ``name`` starts."""
    direct = set(JOBS[name].get("needs", []))
    return direct.union(*(_needs(job) for job in direct))


def test_every_job_is_a_known_build_or_publisher():
    assert set(JOBS) == {"meta", "release-ready"} | BUILDS | PUBLISHERS


@pytest.mark.parametrize("publisher", sorted(PUBLISHERS))
def test_publisher_waits_for_every_build_and_the_yes_to_publish(publisher):
    assert BUILDS <= _needs(publisher)
    condition = JOBS[publisher]["if"]
    assert "needs.meta.outputs.publish == 'true'" in condition
    # A status function would let the job run although a build failed.
    assert not any(
        word in condition for word in ("always()", "failure()", "cancelled()")
    )


def test_workflows_that_start_a_release_ask_for_it_to_be_published():
    starts = {
        path.name: command
        for path in WORKFLOWS.glob("*.yml")
        for command in re.findall(
            r"gh workflow run release\.yml(?:.*\\\n)*.*",
            path.read_text(encoding="utf-8"),
        )
    }
    assert set(starts) == {"nightly.yml", "auto-patch-release.yml"}
    for name, command in starts.items():
        assert "-f dry_run=false" in command, name


@pytest.mark.parametrize("publisher", ["publish-pypi", "publish-channel-manifests"])
def test_images_are_built_before_anything_else_is_published(publisher):
    assert "build-docker" in _needs(publisher)


@pytest.mark.parametrize("build", sorted(BUILDS))
def test_builds_do_not_wait_for_publishers(build):
    assert not _needs(build) & PUBLISHERS
