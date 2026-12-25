"""The workflows on GitHub read only files that the repository has."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[4]
_FILE = re.compile(
    r"(?<![\w/.-])((?:docs|scripts|packaging|docker|tests)/[\w./-]+"
    r"\.(?:md|py|sh|ps1|mjs|json|toml|txt)|docker/Dockerfile[\w.]*)(?![\w/*-])"
)
# What a workflow makes itself before it uses it.
_MADE = {"packaging/android/bin/licences.json"}


@pytest.mark.parametrize(
    "workflow", sorted((ROOT / ".github/workflows").glob("*.yml")), ids=lambda p: p.stem
)
def test_every_file_a_workflow_names_is_there(workflow):
    """The last step of a release would otherwise be the first to notice."""
    named = set(_FILE.findall(workflow.read_text(encoding="utf-8")))
    assert [path for path in sorted(named - _MADE) if not (ROOT / path).exists()] == []
