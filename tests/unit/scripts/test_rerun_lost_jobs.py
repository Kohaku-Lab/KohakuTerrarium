"""Only runs that failed purely for want of a runner are re-run, a bounded number of times."""

import importlib.util
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "rerun_lost_jobs.py"
_spec = importlib.util.spec_from_file_location("rerun_lost_jobs", SCRIPT)
rerun = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rerun)

LOST = "The job was not acquired by Runner of type hosted even after multiple attempts"
CANCELLED = "The run was canceled by @someone."
NOW = datetime(2026, 1, 2, tzinfo=timezone.utc)


def _job(job_id: int, conclusion: str, runner: int = 0, steps: int = 0) -> dict:
    return {
        "id": job_id,
        "name": f"job-{job_id}",
        "conclusion": conclusion,
        "runner_id": runner,
        "steps": [{}] * steps,
    }


def _run(**changes) -> dict:
    run = {
        "id": 7,
        "event": "push",
        "status": "completed",
        "conclusion": "failure",
        "run_attempt": 1,
        "run_number": 10,
        "head_sha": "abc",
        "head_branch": "main",
        "head_repository": {"owner": {"login": "someone"}},
    }
    return {**run, **changes}


class FakeGitHub:
    """Answers the API paths the script reads and records what it posts."""

    def __init__(
        self, runs, jobs, notes=None, heads=(), refuse=False, workflow="ci.yml"
    ):
        self.workflow = workflow
        self.runs, self.jobs, self.notes = runs, jobs, notes or {}
        self.heads, self.refuse = heads, refuse
        self.posted: list[str] = []

    def __call__(self, path: str, *args: str):
        if "POST" in args:
            if self.refuse:
                raise subprocess.CalledProcessError(1, "gh")
            self.posted.append(path)
            return None
        if "/annotations" in path:
            job_id = int(path.split("/check-runs/")[1].split("/")[0])
            return [{"message": self.notes.get(job_id, LOST)}]
        if "/workflows/" in path:
            return {"workflow_runs": self.runs if f"/{self.workflow}/" in path else []}
        if path.endswith("/pulls"):
            return [{"head": {"sha": sha}} for sha in self.heads]
        return {"jobs": self.jobs}


def _sweep(github, dry_run=False) -> list[str]:
    return rerun.sweep(github, "o/r", NOW, dry_run)


def test_run_that_only_lacked_runners_is_rerun():
    jobs = [_job(1, "success", 5, 3), _job(2, "cancelled"), _job(3, "skipped")]
    github = FakeGitHub([_run()], jobs)
    assert _sweep(github) == ["ci.yml 7 (main): rerun"]
    assert github.posted == ["repos/o/r/actions/runs/7/rerun-failed-jobs"]


def test_dry_run_reports_without_posting():
    github = FakeGitHub([_run()], [_job(2, "cancelled")])
    assert _sweep(github, dry_run=True) == ["ci.yml 7 (main): rerun"]
    assert github.posted == []


@pytest.mark.parametrize(
    ("job", "notes"),
    [
        (_job(1, "failure", 5, 3), {}),
        (_job(1, "timed_out", 5, 3), {}),
        (_job(1, "cancelled", 5, 3), {}),
        (_job(1, "cancelled"), {1: CANCELLED}),
    ],
    ids=["test-failure", "timeout", "cancelled-while-running", "cancelled-in-queue"],
)
def test_any_other_unsuccessful_job_keeps_the_run_as_it_is(job, notes):
    github = FakeGitHub([_run()], [_job(2, "cancelled"), job], notes)
    (line,) = _sweep(github)
    assert "job-1" in line and "for another reason" in line
    assert github.posted == []


@pytest.mark.parametrize(
    ("workflow", "attempt", "expected"),
    [
        ("ci.yml", 3, True),
        ("ci.yml", 4, False),
        # the macOS files of a release that is out: tried as long as GitHub allows
        ("release.yml", 40, True),
        ("release.yml", 50, False),
    ],
)
def test_attempts_are_bounded(workflow, attempt, expected):
    runs = [_run(run_attempt=attempt)]
    github = FakeGitHub(runs, [_job(2, "cancelled")], workflow=workflow)
    _sweep(github)
    assert bool(github.posted) is expected


@pytest.mark.parametrize(
    "changes",
    [{"status": "in_progress", "conclusion": None}, {"conclusion": "success"}],
)
def test_running_and_green_runs_are_not_reported(changes):
    github = FakeGitHub([_run(**changes)], [_job(2, "cancelled")])
    assert _sweep(github) == [] and github.posted == []


@pytest.mark.parametrize(
    ("heads", "changes", "newer", "expected"),
    [
        (["abc"], {}, None, True),
        (["def"], {}, None, False),
        ([], {}, None, False),
        (["abc"], {"head_repository": None}, None, False),
        (["abc"], {}, {"run_number": 11}, False),
        (["abc"], {}, {"run_number": 11, "event": "push"}, True),
    ],
    ids=["head", "pushed-over", "closed", "fork-gone", "reopened", "other-event"],
)
def test_pull_request_run_must_still_be_current(heads, changes, newer, expected):
    runs = [_run(event="pull_request", **changes)]
    if newer:
        other = {"id": 8, "event": "pull_request", "status": "in_progress", **newer}
        runs.append(_run(**other))
    github = FakeGitHub(runs, [_job(2, "cancelled")], heads=heads)
    _sweep(github)
    assert bool(github.posted) is expected


def test_refused_rerun_does_not_stop_the_sweep():
    runs = [_run(), _run(id=8)]
    github = FakeGitHub(runs, [_job(2, "cancelled")], refuse=True)
    assert [line.rsplit(": ", 1)[1] for line in _sweep(github)] == [
        "GitHub refused the re-run"
    ] * 2
