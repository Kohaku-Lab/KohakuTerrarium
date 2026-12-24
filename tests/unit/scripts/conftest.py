"""Run the scripts of the repository; they are no part of the installed package."""

import sys

import pytest

from tests.helpers.scripts import ROOT, load_script


@pytest.fixture
def repo_root():
    """The checkout under test."""
    return ROOT


@pytest.fixture
def scripts_dir(repo_root):
    """The folder of the scripts, for tests that start one as a program."""
    return repo_root / "scripts"


@pytest.fixture
def run(monkeypatch):
    """Call the ``main`` of ``scripts/<name>.py`` with these arguments."""

    def _run(name: str, *args):
        script = load_script(f"scripts/{name}.py")
        monkeypatch.setattr(sys, "argv", [name, *map(str, args)])
        return script.main()

    return _run


@pytest.fixture
def outputs(run, tmp_path):
    """Like ``run``, and return what the script tells the workflow."""

    def _outputs(name: str, *args) -> dict[str, str]:
        file = tmp_path / "github-output"
        assert not run(name, *args, "--github-output", file)
        lines = file.read_text(encoding="utf-8").splitlines()
        return dict(line.split("=", 1) for line in lines)

    return _outputs
