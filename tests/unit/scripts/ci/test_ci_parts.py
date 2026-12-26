"""The jobs of CI that share a tier run each of its test files once."""

import re
from collections import Counter
from pathlib import Path

import pytest
import yaml

from tests.helpers.scripts import load_script

ci_matrix = load_script("scripts/ci_matrix.py")
GUARDS = {"tests/unit/test_file_sizes.py", "tests/unit/test_dep_graph_lint.py"}


@pytest.fixture
def ci(repo_root):
    """The jobs of ``ci.yml``."""
    text = (repo_root / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    return yaml.safe_load(text)["jobs"]


@pytest.fixture
def taken(run, repo_root, monkeypatch, tmp_path):
    """The files that the jobs of ``cells`` run, by the command of the workflow."""
    monkeypatch.chdir(repo_root)

    def _taken(job, cells) -> Counter:
        [command] = [
            step["run"] for step in job["steps"] if "ci_parts.py" in step.get("run", "")
        ]
        found = Counter()
        for cell in cells:
            words = re.sub(
                r"\$\{\{ matrix\.([\w-]+) \}\}", lambda key: cell[key[1]], command
            ).split()
            to = tmp_path / "part.txt"
            args = words[words.index("scripts/ci_parts.py") + 1 : words.index("--to")]
            run("ci_parts", *args, "--to", to)
            found.update(to.read_text(encoding="utf-8").splitlines())
        return found

    return _taken


def _all(root: Path, *tiers: str) -> set[str]:
    files = [file for tier in tiers for file in (root / tier).rglob("test_*.py")]
    return {file.relative_to(root).as_posix() for file in files}


def test_every_system_runs_every_unit_and_integration_file_once(ci, taken, repo_root):
    cells = ci_matrix.python_cells("push", ["src/a.py"])
    systems = {(cell["os"], cell["python-version"]) for cell in cells}
    assert len(systems) == 3
    for system in systems:
        mine = [c for c in cells if (c["os"], c["python-version"]) == system]
        found = taken(ci["test"], mine)
        assert set(found) == _all(repo_root, "tests/unit", "tests/integration") - GUARDS
        assert set(found.values()) == {1}
    guards = " ".join(step.get("run", "") for step in ci["guards"]["steps"])
    assert all(file in guards for file in GUARDS)


def test_a_commit_of_the_docs_alone_runs_the_tests_that_read_them(ci, taken, repo_root):
    found = taken(ci["docs-check"], [{}])
    read = {
        *_all(repo_root, "tests/unit/docs"),
        "tests/e2e/command/test_scripts_page.py",
        "tests/integration/packages/test_first_package.py",
        "tests/integration/packages/test_pages.py",
        "tests/unit/cli/documented/test_reference.py",
        "tests/unit/test_tool_doc_shape.py",
    }
    assert read <= set(found) and len(found) < 30


def test_the_e2e_jobs_run_every_e2e_file_once(ci, taken, repo_root):
    job = ci["test-e2e"]
    found = taken(job, job["strategy"]["matrix"]["include"])
    assert set(found) == _all(repo_root, "tests/e2e")
    assert set(found.values()) == {1}


@pytest.mark.parametrize("part", ["0-of-2", "3-of-2", "1/2"])
def test_a_part_that_does_not_exist_is_refused(run, tmp_path, part):
    with pytest.raises(SystemExit):
        run("ci_parts", part, "tests/unit", "--to", tmp_path / "part.txt")


def test_a_part_without_a_file_is_refused(run, tmp_path):
    """Fault: with an empty list pytest runs the folders of its settings instead."""
    (tmp_path / "test_one.py").touch()
    run("ci_parts", "1-of-1", tmp_path, "--to", tmp_path / "part.txt")
    with pytest.raises(SystemExit):
        run("ci_parts", "2-of-2", tmp_path, "--to", tmp_path / "part.txt")
