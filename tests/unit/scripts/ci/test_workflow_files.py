"""The workflows on GitHub: the files they name, and what may run on a Mac of our own."""

import re
from pathlib import Path

import pytest
import yaml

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


def _macs():
    """Each job that can run on a Mac of our own: its workflow, its name, and what it says."""
    for path in sorted((ROOT / ".github/workflows").glob("*.yml")):
        told = yaml.safe_load(path.read_text(encoding="utf-8"))
        for name, job in told["jobs"].items():
            if "inputs.mac" in str(job.get("runs-on")):
                yield pytest.param(told, job, id=f"{path.stem}-{name}")


# Without a label each of these is a machine of GitHub's.
_WAYS = {
    "${{ startsWith(matrix.os, 'macos') && inputs.mac || matrix.os }}",
    "${{ inputs.dry_run && inputs.mac || matrix.os }}",
    "${{ inputs.mac || 'macos-15' }}",
}


@pytest.mark.parametrize("workflow, job", list(_macs()))
def test_a_mac_of_our_own_gets_no_secret_and_no_way_in(workflow, job):
    """It belongs to a person. A key would lie on it, and a token could change the repository."""
    assert job["runs-on"] in _WAYS
    said = str({**job, "runs-on": ""})
    assert "secrets." not in said and "github.token" not in said
    assert not job.keys() & {"environment", "secrets", "container", "services"}
    may = job.get("permissions", workflow["permissions"])
    assert set(may.values()) == {"read"}
    steps = " ".join(
        str(step.get("run")) for step in job["steps"] if "Linux" not in str(step)
    )
    assert not re.search(r"\b(sudo|brew)\b", steps)
    # It looks for /Users/runner, which only GitHub's Macs have.
    assert not any(
        str(s.get("uses")).startswith("actions/setup-python") for s in job["steps"]
    )
    # What it built is not in the cache that a signed release starts from.
    caches = [s["with"] for s in job["steps"] if "rust-cache" in str(s.get("uses"))]
    assert all(cache.get("save-if") == "${{ !inputs.mac }}" for cache in caches)


@pytest.mark.parametrize(
    "path", sorted((ROOT / ".github/workflows").glob("*.yml")), ids=lambda p: p.stem
)
def test_only_a_start_by_hand_names_a_mac(path):
    """A pull request of anybody runs the workflows too, and must find no label there."""
    text = path.read_text(encoding="utf-8")
    # YAML reads the word ``on`` as true.
    events = yaml.safe_load(text)[True]
    inputs = {
        name: said["inputs"]
        for name, said in events.items()
        if isinstance(said, dict) and said.get("inputs")
    }
    named = [name for name, those in inputs.items() if "mac" in those]
    assert named == (["workflow_dispatch"] if "inputs.mac" in text else [])
    assert all(inputs[name]["mac"]["default"] == "" for name in named)
    assert "self-hosted" not in text
    # These run with the rights of the repository on what a stranger sent.
    assert not events.keys() & {"pull_request_target", "workflow_run", "issue_comment"}
