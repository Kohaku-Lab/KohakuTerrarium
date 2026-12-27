"""Execute release.yml's ``meta`` resolution and pin what it decides.

The whole release process keys off this one shell step: which version is
built, which channel it lands in, whether it is a prerelease, and how many
dated nightlies survive the prune. A mistake here is only observable in
production, so the script is run here directly rather than reviewed by eye.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from tests.helpers.scripts import ROOT

WORKFLOW = ROOT / ".github" / "workflows" / "release.yml"

# The step is POSIX shell and the fixtures below install an executable
# `#!/bin/sh` stub, neither of which Windows can honour even when Git Bash
# puts a `bash` on PATH. The workflow itself only ever runs on Linux.
pytestmark = pytest.mark.skipif(
    sys.platform == "win32" or shutil.which("bash") is None,
    reason="release workflow steps are POSIX shell; runs on Linux and macOS only",
)

NIGHTLY = {"ref": "main", "version": "2.1.2.dev20260904", "channel": "nightly"}
#: What a run by hand is given while ``pyproject.toml`` may name a candidate.
RELEASE = {"version": "2.1.2"}
NIGHTLY_NO_DRY_RUN = {**NIGHTLY, "dry_run": "false"}


def _meta_script() -> str:
    data = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    steps = data["jobs"]["meta"]["steps"]
    return next(s for s in steps if s.get("id") == "m")["run"]


def _run(
    tmp_path,
    *,
    ref="",
    version="",
    channel="",
    dry_run="",
    event="workflow_dispatch",
    git_ref,
    git_ref_name,
):
    script = _meta_script()
    for placeholder, value in (
        ("${{ inputs.ref }}", ref),
        ("${{ inputs.version }}", version),
        ("${{ inputs.channel }}", channel),
        ("${{ inputs.dry_run }}", dry_run),
    ):
        script = script.replace(placeholder, value)

    out = tmp_path / "gh_output"
    out.touch()

    # The step reads the published nightly manifest. Stub curl to fail so the
    # test stays offline and exercises the no-previous-manifest fallback.
    stub_dir = tmp_path / "stub"
    stub_dir.mkdir(exist_ok=True)
    curl = stub_dir / "curl"
    curl.write_text("#!/bin/sh\nexit 1\n")
    curl.chmod(0o755)
    subprocess.run(
        ["bash", "-c", script],
        cwd=ROOT,
        check=True,
        capture_output=True,
        env={
            # The step shells out to `python`; CI has no .venv and macOS
            # ships no bare `python`, so put this interpreter on PATH.
            "PATH": os.pathsep.join(
                [
                    str(stub_dir),
                    str(Path(sys.executable).parent),
                    "/usr/bin",
                    "/bin",
                    "/usr/local/bin",
                ]
            ),
            "GITHUB_EVENT_NAME": event,
            "GITHUB_REF": git_ref,
            "GITHUB_REF_NAME": git_ref_name,
            "GITHUB_OUTPUT": str(out),
            "GITHUB_STEP_SUMMARY": str(tmp_path / "summary"),
        },
    )
    parsed = {}
    for line in out.read_text().splitlines():
        if "=" in line:
            key, _, value = line.partition("=")
            parsed[key] = value
    return parsed


class TestReleaseMeta:
    @pytest.mark.parametrize(
        "event, git_ref, inputs, publish",
        [
            ("push", "refs/tags/v2.1.2", {}, "true"),
            ("workflow_dispatch", "refs/heads/main", {"dry_run": "true"}, "false"),
            ("workflow_dispatch", "refs/heads/main", {}, "false"),
            ("workflow_dispatch", "refs/tags/v2.1.2", {"dry_run": "false"}, "true"),
            ("workflow_dispatch", "refs/tags/v2.1.2", {}, "false"),
            ("workflow_dispatch", "refs/heads/main", NIGHTLY_NO_DRY_RUN, "true"),
            ("workflow_dispatch", "refs/heads/main", NIGHTLY, "false"),
        ],
        ids=[
            "tag-push",
            "by-hand-dry-run",
            "by-hand-input-missing",
            "patch-release",
            "patch-release-input-missing",
            "nightly",
            "nightly-input-missing",
        ],
    )
    def test_only_a_tag_push_or_an_explicit_no_to_a_dry_run_publishes(
        self, tmp_path, event, git_ref, inputs, publish
    ):
        meta = _run(
            tmp_path,
            event=event,
            git_ref=git_ref,
            git_ref_name=git_ref.rsplit("/", 1)[1],
            **{"channel": "" if event == "push" else "stable", **RELEASE, **inputs},
        )
        assert meta["publish"] == publish

    def test_stable_tag_push_builds_the_tag_and_prunes_the_backlog(self, tmp_path):
        meta = _run(tmp_path, git_ref="refs/tags/v2.1.2", git_ref_name="v2.1.2")
        assert meta["version"] == "2.1.2"
        assert meta["channel"] == "stable"
        assert meta["channels"].split() == ["stable", "beta"]
        assert meta["tag"] == "v2.1.2"
        assert meta["prerelease"] == "false"
        # The tag already carries the version; nothing is stamped.
        assert meta["stamp"] == "false"
        # A release supersedes the nightly backlog.
        assert meta["keep_nightlies"] == "1"
        assert meta["max_releases"] == ""

    def test_nightly_dispatch_is_dated_prerelease_and_bounded(self, tmp_path):
        meta = _run(
            tmp_path,
            ref="main",
            version="2.1.2.dev20260904",
            channel="nightly",
            git_ref="refs/heads/main",
            git_ref_name="main",
        )
        assert meta["version"] == "2.1.2.dev20260904"
        assert meta["channel"] == "nightly"
        assert meta["tag"].startswith("nightly-")
        assert meta["title"].startswith("Nightly ")
        assert meta["prerelease"] == "true"
        assert meta["stamp"] == "true"
        # Manifest entries must not outlive the releases they point at.
        assert meta["keep_nightlies"] == meta["max_releases"] == "5"
        # Sidecars carry this into the channel manifest, which is what anchors
        # the NEXT nightly's commit list.
        assert meta["build_id"].split("-")[-1] == meta["sha"][:7]
        # No previous manifest reachable: fall back to the last stable tag
        # rather than inventing a range.
        assert meta["notes_since"] == "auto"

    def test_manual_stable_dispatch_prunes_nothing(self, tmp_path):
        # Not a release: deleting four nightlies because someone pressed
        # "Run workflow" would be a surprise.
        meta = _run(
            tmp_path,
            channel="stable",
            git_ref="refs/heads/main",
            git_ref_name="main",
            **RELEASE,
        )
        assert meta["channel"] == "stable"
        assert meta["keep_nightlies"] == ""

    def test_a_run_that_is_given_no_version_builds_the_one_of_pyproject(self, tmp_path):
        meta = _run(
            tmp_path, channel="beta", git_ref="refs/heads/main", git_ref_name="main"
        )
        assert meta["stamp"] == "false"
        assert meta["version"][0].isdigit(), meta["version"]

    @pytest.mark.parametrize(
        ("tag", "channel"),
        [
            ("v2.2.0rc1", ""),
            ("v2.2.0rc1", "beta"),
            ("v2.2.0b1", ""),
            ("v2.0.0.dev6", ""),
        ],
    )
    def test_a_prerelease_reaches_only_beta_and_leaves_the_nightlies(
        self, tmp_path, tag, channel
    ):
        meta = _run(
            tmp_path, git_ref=f"refs/tags/{tag}", git_ref_name=tag, channel=channel
        )
        assert meta["prerelease"] == "true"
        assert meta["channel"] == meta["channels"] == "beta"
        assert meta["keep_nightlies"] == ""

    @pytest.mark.parametrize(
        "started",
        [
            {"git_ref": "refs/tags/v2.2.0rc1", "git_ref_name": "v2.2.0rc1"},
            {
                "git_ref": "refs/heads/main",
                "git_ref_name": "main",
                "version": "2.2.0rc1",
            },
        ],
        ids=["its-tag", "its-number"],
    )
    def test_a_run_that_would_put_a_prerelease_on_stable_ends_at_once(
        self, tmp_path, started
    ):
        """Fault: the channel of a run by hand is ``stable`` when nobody touches it,
        and everybody would be offered the candidate."""
        with pytest.raises(subprocess.CalledProcessError):
            _run(tmp_path, event="workflow_dispatch", channel="stable", **started)
        assert not (tmp_path / "gh_output").read_text()
