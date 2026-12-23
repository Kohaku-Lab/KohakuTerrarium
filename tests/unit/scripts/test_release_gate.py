"""Nothing is published before every build of the release has succeeded."""

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
JOBS = yaml.safe_load(
    (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
)["jobs"]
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


@pytest.mark.parametrize("publisher", ["publish-pypi", "publish-channel-manifests"])
def test_images_are_built_before_anything_else_is_published(publisher):
    assert "build-docker" in _needs(publisher)


@pytest.mark.parametrize("build", sorted(BUILDS))
def test_builds_do_not_wait_for_publishers(build):
    assert not _needs(build) & PUBLISHERS
