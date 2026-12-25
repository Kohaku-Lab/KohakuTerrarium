"""Pin which jobs each kind of CI run asks for."""

import json

import pytest

from tests.helpers.scripts import load_script

ci_matrix = load_script("scripts/ci_matrix.py")


def _versions(event: str, system: str) -> list[str]:
    cells = ci_matrix.python_cells(event)
    return sorted({cell["python-version"] for cell in cells if cell["os"] == system})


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
def test_the_workflow_gets_both_lists(outputs, tmp_path, listed):
    changed = tmp_path / "changed.txt"
    if listed:
        changed.write_text("src/a.py\n", encoding="utf-8")
    args = ["--event", "pull_request", "--changed-files", changed]
    told = outputs("ci_matrix", *args)
    values = {name: json.loads(value) for name, value in told.items()}
    first = {"os": "macos-latest", "python-version": "3.13", "part": "1-of-3"}
    assert first in values["tests"]
    # An unreadable list of changes keeps every optional job.
    assert ("macos-latest" in values["shells"]) is not listed
    assert values["site"] is not listed
