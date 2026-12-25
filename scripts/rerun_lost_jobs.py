"""Re-run recent CI and release runs that failed only for want of a runner.

A job that GitHub never assigned to a runner ends as cancelled without having
run a step. A run is re-run when every unsuccessful job in it is such a job, so
a failed test is never retried. The attempt limit bounds the retries.
"""

import argparse
import json
import subprocess
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any

# The attempts per workflow. A release is out without its macOS files until a Mac
# comes, so it is tried for the whole window; GitHub allows 50.
MAX_ATTEMPTS = {"ci.yml": 4, "release.yml": 45}
WINDOW = timedelta(hours=24)
NO_RUNNER = "was not acquired by Runner"
FINE = {"success", "skipped", "neutral"}

Api = Callable[..., Any]


def gh_api(path: str, *args: str) -> Any:
    """Call the GitHub API through ``gh`` and return the decoded response."""
    done = subprocess.run(
        ["gh", "api", path, *args], check=True, stdout=subprocess.PIPE, encoding="utf-8"
    )
    return json.loads(done.stdout) if done.stdout.strip() else None


def got_no_runner(api: Api, repo: str, job: dict) -> bool:
    """Whether GitHub gave up finding a runner, as opposed to a cancelled job."""
    if job["conclusion"] != "cancelled" or job.get("steps") or job.get("runner_id"):
        return False
    notes = api(f"repos/{repo}/check-runs/{job['id']}/annotations") or []
    return any(NO_RUNNER in (note.get("message") or "") for note in notes)


def is_current(api: Api, repo: str, run: dict, runs: list[dict]) -> bool:
    """Whether a pull request run still describes the head of an open one.

    Re-running an outdated run would cancel the current run of the same PR.
    """
    if run["event"] != "pull_request":
        return True
    source = run.get("head_repository")
    if not source:
        return False
    if any(
        other["event"] == "pull_request"
        and other["head_sha"] == run["head_sha"]
        and other["run_number"] > run["run_number"]
        for other in runs
    ):
        return False
    head = f"{source['owner']['login']}:{run['head_branch']}"
    pulls = api(
        f"repos/{repo}/pulls", "-X", "GET", "-f", "state=open", "-f", f"head={head}"
    )
    return any(pull["head"]["sha"] == run["head_sha"] for pull in pulls or [])


def verdict(api: Api, repo: str, run: dict, runs: list[dict], max_attempts: int) -> str:
    """Return ``rerun``, or the reason the run is left alone."""
    if run["status"] != "completed":
        return "still running"
    if run["conclusion"] in FINE:
        return "successful"
    if run["run_attempt"] >= max_attempts:
        return f"already tried {run['run_attempt']} times"
    listing = api(f"repos/{repo}/actions/runs/{run['id']}/jobs?per_page=100")
    bad = [job for job in listing["jobs"] if job["conclusion"] not in FINE]
    if not bad:
        return "no unsuccessful job"
    for job in bad:
        if not got_no_runner(api, repo, job):
            return f"{job['name']}: {job['conclusion']} for another reason"
    if not is_current(api, repo, run, runs):
        return "outdated pull request run"
    return "rerun"


def sweep(api: Api, repo: str, now: datetime, dry_run: bool) -> list[str]:
    """Check every recent run once; return one report line per unsuccessful run."""
    since = (now - WINDOW).strftime("%Y-%m-%dT%H:%M:%SZ")
    report = []
    for workflow, max_attempts in MAX_ATTEMPTS.items():
        runs = api(
            f"repos/{repo}/actions/workflows/{workflow}/runs"
            f"?per_page=100&created=%3E%3D{since}"
        )["workflow_runs"]
        for run in runs:
            result = verdict(api, repo, run, runs, max_attempts)
            if result in ("still running", "successful"):
                continue
            if result == "rerun" and not dry_run:
                path = f"repos/{repo}/actions/runs/{run['id']}/rerun-failed-jobs"
                try:
                    api(path, "-X", "POST")
                except subprocess.CalledProcessError:
                    result = "GitHub refused the re-run"
            report.append(f"{workflow} {run['id']} ({run['head_branch']}): {result}")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, help="owner/name")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    report = sweep(gh_api, args.repo, datetime.now(timezone.utc), args.dry_run)
    print("\n".join(report) or "no unsuccessful run")


if __name__ == "__main__":
    main()
