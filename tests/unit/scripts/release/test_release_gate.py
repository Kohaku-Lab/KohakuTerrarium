"""Nothing is published before the builds it needs have succeeded, and only macOS waits for a Mac."""

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[4]
WORKFLOWS = ROOT / ".github" / "workflows"
JOBS = yaml.safe_load((WORKFLOWS / "release.yml").read_text(encoding="utf-8"))["jobs"]
BUILDS = {
    "build-wheel",
    "build-release-tree",
    "build-terminal-runtime",
    "build-terminal-setup",
    "build-desktop-tauri",
    "build-linux-packages",
    "package-indexes",
}
PUBLISHERS = {
    "build-docker",
    "publish-pypi",
    "publish-channel-manifests",
    "github-release",
    "build-android",
    "publish-package-indexes",
    "publish-winget",
}
MAC_BUILDS = {
    "build-macos-release-tree",
    "build-macos-terminal-runtime",
    "build-macos-desktop",
    "build-macos-portable",
}
# On Linux, with what a Mac built.
MAC_FOLLOWERS = {"sign-macos-updater"}
MAC_PUBLISHERS = {"publish-macos", "publish-macos-manifests", "publish-homebrew"}
DRY_RUN_CHECKS = {"check-homebrew"}


def _needs(name: str) -> set[str]:
    """Every job that must succeed before ``name`` starts."""
    direct = set(JOBS[name].get("needs", []))
    return direct.union(*(_needs(job) for job in direct))


def test_every_job_is_a_known_build_or_publisher():
    known = {"meta", "release-ready"} | BUILDS | PUBLISHERS | DRY_RUN_CHECKS
    assert set(JOBS) == known | MAC_BUILDS | MAC_FOLLOWERS | MAC_PUBLISHERS


def _runners(job: dict) -> set[str]:
    cells = job.get("strategy", {}).get("matrix", {}).get("include", [])
    return {job.get("runs-on", "")} | {cell.get("os", "") for cell in cells}


def test_only_the_macos_files_wait_for_a_mac():
    """GitHub can be out of Macs for hours, which would hold every system back."""
    on_a_mac = {
        name
        for name, job in JOBS.items()
        if any(runner.startswith("macos") for runner in _runners(job))
    }
    assert on_a_mac == MAC_BUILDS | DRY_RUN_CHECKS
    waiting = {name for name in JOBS if _needs(name) & on_a_mac}
    assert waiting <= MAC_BUILDS | MAC_FOLLOWERS | MAC_PUBLISHERS | DRY_RUN_CHECKS


@pytest.mark.parametrize("publisher", sorted(MAC_PUBLISHERS))
def test_the_macos_files_join_a_release_that_is_out(publisher):
    released = {"github-release", "publish-channel-manifests"}
    assert MAC_BUILDS | MAC_FOLLOWERS | released <= _needs(publisher)


@pytest.mark.parametrize("check", sorted(DRY_RUN_CHECKS))
def test_a_check_of_the_dry_run_holds_no_release_up(check):
    assert JOBS[check]["if"] == "needs.meta.outputs.publish != 'true'"
    assert not any(check in _needs(job) for job in JOBS)


@pytest.mark.parametrize("publisher", sorted(PUBLISHERS | MAC_PUBLISHERS))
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


@pytest.mark.parametrize(
    "publisher",
    [
        "publish-package-indexes",
        "publish-winget",
        "publish-channel-manifests",
        "build-android",
    ],
)
def test_nothing_names_or_joins_a_release_that_is_not_there(publisher):
    assert "github-release" in _needs(publisher)


def test_a_tag_starts_one_workflow_which_alone_makes_the_release():
    """Two of them would race, and the first to finish would publish half a release."""
    # YAML reads the key ``on`` as true
    starts = {
        path.name: yaml.safe_load(path.read_text(encoding="utf-8"))[True]
        for path in WORKFLOWS.glob("*.yml")
    }
    assert [
        name for name, on in starts.items() if "tags" in (on.get("push") or {})
    ] == ["release.yml"]


def test_the_package_lists_start_no_build_of_the_site():
    """Cloudflare Pages builds each branch that is pushed without its mark in front."""
    steps = JOBS["publish-package-indexes"]["steps"]
    pushes = [step["run"] for step in steps if "package-index" in step.get("run", "")]
    messages = re.findall(r'git commit .*-m "([^"]*)"', "\n".join(pushes))
    assert messages
    assert all(message.lower().startswith("[cf-pages-skip]") for message in messages)


def test_every_job_builds_the_commit_that_the_first_one_found():
    """A branch can move during a run, and one release would be of two commits."""
    taken = {
        name: {
            step.get("with", {}).get("ref")
            for step in job.get("steps", [])
            if str(step.get("uses")).startswith("actions/checkout@")
        }
        for name, job in JOBS.items()
    }
    assert taken.pop("meta") == {"${{ inputs.ref || github.ref }}"}
    assert set().union(*taken.values()) == {"${{ needs.meta.outputs.sha }}"}
