"""What only one version of Python failed at night stands in a list."""

import json

import pytest


def _job(folder, system: str, python: str, part: str, **tests: str) -> None:
    cases = "".join(
        f'<testcase classname="tests.unit.test_a" name="{name}">'
        + (f'<failure message="{said}&#10;more">x</failure>' if said else "")
        + "</testcase>"
        for name, said in tests.items()
    )
    job = folder / f"test-times-{system}-latest-{python}-{part}"
    job.mkdir(parents=True)
    (job / "tests.xml").write_text(
        f"<testsuites><testsuite>{cases}</testsuite></testsuites>"
    )


@pytest.mark.parametrize("red", [True, False])
def test_only_what_the_other_versions_passed_is_listed(run, tmp_path, red):
    said = "badly formed" if red else ""
    jobs = tmp_path / "jobs"
    for system in ("ubuntu", "macos"):
        _job(jobs, system, "3.13", "1-of-2", version="", everywhere="lost", fine="")
    _job(jobs, "ubuntu", "3.14", "1-of-2", version=said, everywhere="lost", fine="")
    _job(jobs, "macos", "3.14", "1-of-2", version="", everywhere="lost", fine="")
    # What the other versions have not run says nothing of a version.
    _job(jobs, "ubuntu", "3.14", "2-of-2", alone="lost")
    page, to = tmp_path / "page.md", tmp_path / "list.jsonl"
    run("ci_versions", jobs, "--date", "2026-12-27", "--summary", page, "--to", to)
    listed = [json.loads(line) for line in to.read_text("utf-8").splitlines()]
    one = {
        "date": "2026-12-27",
        "test": "tests.unit.test_a::version",
        "python": "3.14",
        "red": ["ubuntu"],
        "green": ["macos"],
        "message": "badly formed",
    }
    assert listed == ([one] if red else [])
    assert ("test_a::version" in page.read_text("utf-8")) is red


def test_the_night_makes_the_list_from_what_the_tests_keep(repo_root):
    """Fault: the names of the artifacts changed, and the list stayed empty for good."""
    text = (repo_root / ".github/workflows/ci.yml").read_text("utf-8")
    kept = "test-times-${{ matrix.os }}-${{ matrix.python-version }}-${{ matrix.part }}"
    assert f"name: {kept}" in text and "pattern: test-times-*-latest-*" in text
