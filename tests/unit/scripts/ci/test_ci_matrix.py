"""Pin which jobs each kind of CI run asks for."""

import json
from pathlib import Path

import pytest
import yaml

from tests.helpers.scripts import load_script

ROOT = Path(__file__).resolve().parents[4]
ci_matrix = load_script("scripts/ci_matrix.py")


def _versions(event: str, others: bool) -> dict[str, list[str]]:
    found: dict[str, set[str]] = {}
    for cell in ci_matrix.python_cells(event, others):
        found.setdefault(cell["os"], set()).add(cell["python-version"])
    return {system: sorted(versions) for system, versions in found.items()}


EVERY = ["3.12", "3.13", "3.14"]
NEWEST_TOO = [*EVERY, "3.15"]


@pytest.mark.parametrize(
    ("event", "others", "windows", "linux", "macos", "arm"),
    [
        ("push", False, ["3.13"], ["3.13"], ["3.13"], None),
        ("pull_request", False, ["3.13"], ["3.13"], ["3.13"], None),
        ("push", True, EVERY, EVERY, ["3.13"], None),
        ("schedule", False, NEWEST_TOO, NEWEST_TOO, NEWEST_TOO, ["3.13"]),
        ("workflow_dispatch", False, NEWEST_TOO, NEWEST_TOO, NEWEST_TOO, ["3.13"]),
    ],
)
def test_every_system_is_there_and_every_python_in_a_full_run(
    event, others, windows, linux, macos, arm
):
    systems = {
        "windows-latest": windows,
        "ubuntu-latest": linux,
        "macos-latest": macos,
        "ubuntu-22.04-arm": arm,
    }
    there = {system: versions for system, versions in systems.items() if versions}
    assert _versions(event, others) == there
    assert ("ubuntu-22.04-arm" in ci_matrix.browser_systems(event)) is bool(arm)


@pytest.mark.parametrize(
    ("changed", "before", "every"),
    [
        (["src/a.py", "tests/helpers/a.py", "tests/conftest.py"], "x>=1", False),
        (["src/a.py", "pyproject.toml"], "x>=1", False),
        (["pyproject.toml"], "x>=2", True),
        (["pyproject.toml"], None, True),
        (["pyproject.toml"], '"', True),
        (["scripts/ci_parts.py"], "x>=1", True),
        ([".github/actions/install-kt/action.yml"], "x>=1", True),
        ([".github/workflows/ci.yml"], "x>=1", True),
        ([".github/workflows/android.yml"], "x>=1", False),
        (None, "x>=1", True),
    ],
)
def test_other_packages_or_another_ci_bring_every_python(
    monkeypatch, tmp_path, changed, before, every
):
    def project(name: str, package: str, lines: int) -> Path:
        file = tmp_path / name
        text = f'[project]\ndependencies = ["{package}"]\n[tool.ruff]\nline-length = {lines}\n'
        file.write_text(text, "utf-8")
        return file

    monkeypatch.setattr(ci_matrix, "PROJECT", project("pyproject.toml", "x>=1", 88))
    was = tmp_path / "missing" if before is None else project("before.toml", before, 80)
    assert ci_matrix.every_python(changed, was) is every


def test_the_first_twenty_jobs_have_every_system():
    """GitHub gives an organisation twenty at once."""
    first = ci_matrix.python_cells("schedule")[:20]
    assert {cell["os"] for cell in first} >= set(ci_matrix.AT_A_PUSH)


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
        ("pull_request", ["examples/terrariums/hand_in/terrarium.yaml"], True),
        ("pull_request", ["packaging/linux/repository/redirects.txt"], True),
        (
            "pull_request",
            ["src/kohakuterrarium-frontend/src/features/looks/play/stage.js"],
            True,
        ),
        ("pull_request", ["src/kohakuterrarium-frontend/src/App.vue"], False),
        ("pull_request", ["tests/unit/site/a.py", ""], False),
        ("pull_request", None, True),
        ("push", ["README.md"], True),
        ("schedule", None, True),
    ],
)
def test_website_job_follows_the_changed_files(event, changed, runs):
    assert ci_matrix.touches(event, changed, ci_matrix.SITE_PATHS) is runs


@pytest.mark.parametrize(
    ("event", "changed", "superseded", "runs"),
    [
        ("push", ["site/src/words/home.mjs", ""], False, "docs"),
        ("push", ["docs/en/guides/mcp.md", "art/creatures/body.mjs"], False, "docs"),
        ("push", ["docs/en/guides/mcp.md"], True, "nothing"),
        ("pull_request", ["docs/en/guides/mcp.md"], False, "docs"),
        ("push", ["docs/en/guides/mcp.md", "src/a.py"], True, "everything"),
        ("push", ["tests/unit/docs/test_redirects.py"], False, "everything"),
        ("push", ["README.md"], False, "everything"),
        ("push", [""], False, "everything"),
        ("push", None, True, "everything"),
        ("schedule", ["docs/en/guides/mcp.md"], True, "everything"),
        ("workflow_dispatch", None, False, "everything"),
    ],
)
def test_only_a_change_beside_the_code_leaves_the_tests_out(
    event, changed, superseded, runs
):
    assert ci_matrix.what_runs(event, changed, superseded) == runs


def test_each_job_knows_what_a_run_is_for():
    """Fault: a new job ran, or was missing, for commits that it says nothing of."""
    text = (ROOT / ".github/workflows/ci.yml").read_text("utf-8")
    jobs = yaml.safe_load(text)["jobs"]
    asked = {name: job.get("if", "") for name, job in jobs.items() if name != "plan"}
    runs = "needs.plan.outputs.runs "
    assert """'["everything", "docs"]'""" in asked.pop("guards")
    assert f"{runs}== 'docs'" in asked.pop("docs-check")
    assert "needs.plan.outputs.site == 'true'" in asked.pop("site-check")
    macs = [name for name, when in asked.items() if '"macos"' in when]
    assert macs == ["test", "desktop-shell"]
    rest = asked.keys() - set(macs)
    assert [name for name in rest if f"{runs}== 'everything'" not in asked[name]] == []


@pytest.mark.parametrize("listed", [True, False])
def test_the_workflow_gets_both_lists(outputs, tmp_path, listed):
    changed = tmp_path / "changed.txt"
    if listed:
        changed.write_text("src/a.py\n", encoding="utf-8")
    args = ["--event", "pull_request", "--changed-files", changed]
    told = outputs("ci_matrix", *args)
    assert told.pop("runs") == "everything"
    values = {name: json.loads(value) for name, value in told.items()}
    first = {"os": "macos-latest", "python-version": "3.13", "part": "1-of-3"}
    assert first in values["tests"]
    # An unreadable list of changes keeps every optional job.
    assert ("macos-latest" in values["shells"]) is not listed
    assert values["site"] is not listed


def test_a_run_on_our_own_mac_brings_no_other_system(outputs):
    """Its other jobs would wait at GitHub, and with them the one that starts the Mac's."""
    args = ["--event", "workflow_dispatch", "--macos-only"]
    told = outputs("ci_matrix", *args)
    tests = json.loads(told["tests"])
    assert {cell["os"] for cell in tests} == {"macos-latest"} and len(tests) == 12
    assert json.loads(told["shells"]) == ["macos-latest"]
    assert (told["runs"], told["site"]) == ("macos", "false")


def test_a_run_beside_that_one_has_all_the_rest(outputs):
    args = ["--event", "workflow_dispatch"]
    whole, rest = (
        {name: json.loads(told[name]) for name in ("tests", "shells", "browsers")}
        for told in (
            outputs("ci_matrix", *args),
            outputs("ci_matrix", *args, "--without-macos"),
        )
    )
    assert "macos" not in str(rest) and rest["browsers"] == whole["browsers"]
    tests = [cell for cell in whole["tests"] if cell["os"] != "macos-latest"]
    assert rest["tests"] == tests and len(tests) == 30
    assert [*rest["shells"], "macos-latest"] == whole["shells"]


def test_half_a_run_lets_no_release_out():
    folder = ROOT / ".github/workflows"
    name = yaml.safe_load((folder / "ci.yml").read_text("utf-8"))["run-name"]
    assert name == (
        "${{ inputs.without_macos && 'without macOS' || inputs.mac && !inputs.windows"
        " && !inputs.linux && 'macOS alone' || '' }}"
    )
    reads = (folder / "auto-patch-release.yml").read_text("utf-8")
    assert '.displayTitle | IN(\\"macOS alone\\", \\"without macOS\\") | not' in reads
    assert 'startswith("test (")' in reads, "nor does one of the docs alone"
