"""Pin which jobs each kind of CI run asks for."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "ci_matrix.py"
_spec = importlib.util.spec_from_file_location("ci_matrix", SCRIPT)
ci_matrix = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ci_matrix)


def _versions(event: str, system: str) -> list[str]:
    cells = ci_matrix.python_cells(event)
    return [cell["python-version"] for cell in cells if cell["os"] == system]


@pytest.mark.parametrize(
    ("event", "macos"),
    [
        ("pull_request", ["3.13"]),
        ("push", ["3.13"]),
        ("schedule", ["3.12", "3.13", "3.14"]),
        ("workflow_dispatch", ["3.12", "3.13", "3.14"]),
    ],
)
def test_only_full_runs_take_every_macos_version(event, macos):
    assert _versions(event, "macos-latest") == macos
    assert _versions(event, "ubuntu-latest") == ["3.12", "3.13", "3.14"]
    assert _versions(event, "windows-latest") == ["3.12", "3.13"]


@pytest.mark.parametrize(
    ("event", "changed", "macos"),
    [
        ("pull_request", ["src/a.py", "docs/packaging/desktop/x.md"], False),
        ("pull_request", [], False),
        ("pull_request", ["src/a.py", "packaging/desktop/README.md"], True),
        ("pull_request", ["packaging/icons/app.icns"], True),
        ("pull_request", [".github/workflows/ci.yml"], True),
        ("pull_request", None, True),
        ("push", None, True),
        ("schedule", None, True),
    ],
)
def test_macos_shell_job_follows_the_changed_files(event, changed, macos):
    systems = ci_matrix.shell_systems(event, changed)
    assert ("macos-latest" in systems) is macos
    assert {"windows-latest", "ubuntu-22.04", "ubuntu-22.04-arm"} <= set(systems)


@pytest.mark.parametrize(
    ("event", "changed", "runs"),
    [
        ("pull_request", ["site/src/words/home.mjs"], True),
        ("pull_request", ["README.md", "docs/en/guides/mcp.md"], True),
        ("pull_request", ["src/kohakuterrarium/core/events.py"], True),
        ("pull_request", ["art/creatures/body.mjs"], True),
        ("pull_request", ["scripts/ci_matrix.py"], True),
        ("pull_request", ["src/kohakuterrarium-frontend/src/App.vue"], False),
        ("pull_request", ["tests/unit/site/a.py", ""], False),
        ("pull_request", None, True),
        ("push", ["README.md"], True),
        ("schedule", None, True),
    ],
)
def test_website_job_follows_the_changed_files(event, changed, runs):
    assert ci_matrix.touches(event, changed, ci_matrix.SITE_PATHS) is runs


@pytest.mark.parametrize("listed", [True, False])
def test_command_writes_json_outputs(tmp_path, listed):
    changed = tmp_path / "changed.txt"
    if listed:
        changed.write_text("tests/a.py\n", encoding="utf-8")
    output = tmp_path / "out"
    command = [sys.executable, str(SCRIPT), "--event", "pull_request"]
    command += ["--changed-files", str(changed), "--github-output", str(output)]
    subprocess.run(command, check=True, capture_output=True)
    lines = output.read_text(encoding="utf-8").splitlines()
    values = {k: json.loads(v) for k, v in (line.split("=", 1) for line in lines)}
    assert {"os": "macos-latest", "python-version": "3.13"} in values["tests"]
    # An unreadable list of changes keeps every optional job.
    assert ("macos-latest" in values["shells"]) is not listed
    assert values["site"] is not listed
