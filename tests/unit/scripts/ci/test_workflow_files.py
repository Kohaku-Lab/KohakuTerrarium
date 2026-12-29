"""The workflows on GitHub: the files they name, and what may run on a machine of our own."""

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


def _macs(label):
    """Each job that ``label`` can bring to a machine of our own: its workflow, name and content."""
    for path in sorted((ROOT / ".github/workflows").glob("*.yml")):
        told = yaml.safe_load(path.read_text(encoding="utf-8"))
        for name, job in told["jobs"].items():
            if re.search(rf"inputs\.{label}\b", str(job.get("runs-on"))):
                yield pytest.param(told, job, id=f"{path.stem}-{name}")


def _secrets(said):
    return set(re.findall(r"secrets\.(\w+)", str(said)))


# Without a label each of these is a machine of GitHub's.
_TESTS = (
    "${{ startsWith(matrix.os, 'macos') && inputs.mac"
    " || startsWith(matrix.os, 'windows') && inputs.windows"
    " || matrix.os == 'ubuntu-22.04-arm' && inputs.arm"
    " || matrix.os == 'ubuntu-latest' && inputs.linux || matrix.os }}"
)
_LINUX = {
    _TESTS,
    "${{ inputs.linux || 'ubuntu-latest' }}",
    "${{ matrix.page && inputs.linux || 'ubuntu-latest' }}",
    "${{ matrix.os == 'ubuntu-latest' && inputs.linux || matrix.os }}",
}
_WAYS = {
    _TESTS,
    "${{ startsWith(matrix.os, 'macos') && inputs.mac || matrix.os }}",
    "${{ inputs.mac || matrix.os }}",
    "${{ inputs.mac || 'macos-15' }}",
}
_ARM = "${{ inputs.machine || 'ubuntu-22.04-arm' }}"
_SIGNS = "${{ inputs.mac_sign || matrix.os }}"


def _check_what_all_of_them_keep(workflow, job):
    """It belongs to a person: no way back into the repository, and nothing it may not do."""
    assert "github.token" not in str(job)
    assert not job.keys() & {"environment", "secrets", "container", "services"}
    may = job.get("permissions", workflow["permissions"])
    assert set(may.values()) == {"read"}
    steps = " ".join(
        str(step.get("run"))
        for step in job["steps"]
        if not re.search(r"Linux|!inputs\.linux \}\}|-arm'\)", str(step))
    )
    assert not re.search(r"\b(sudo|brew)\b", steps)
    # It looks for /Users/runner, which only GitHub's Macs have.
    assert not any(
        str(s.get("uses")).startswith("actions/setup-python") for s in job["steps"]
    )


@pytest.mark.parametrize("workflow, job", list(_macs("mac")))
def test_a_mac_of_our_own_gets_no_secret_and_no_way_in(workflow, job):
    assert job["runs-on"] in _WAYS
    assert not _secrets(job)
    _check_what_all_of_them_keep(workflow, job)
    # What it built is not in the cache that a signed release starts from.
    caches = [s["with"] for s in job["steps"] if "rust-cache" in str(s.get("uses"))]
    assert all(cache.get("save-if") == "${{ !inputs.mac }}" for cache in caches)


@pytest.mark.parametrize("workflow, job", list(_macs("mac")))
def test_what_the_tests_write_there_does_not_name_the_computer(workflow, job):
    steps = job["steps"]
    writes = [at for at, s in enumerate(steps) if "--junitxml" in str(s.get("run"))]
    keeps = [
        at for at, s in enumerate(steps) if "upload-artifact" in str(s.get("uses"))
    ]
    for at in writes:
        between = steps[at + 1 : min(k for k in keeps if k > at)]
        assert [s["if"] for s in between if "hostname" in s["run"]] == [
            "always() && inputs.mac"
        ]


@pytest.mark.parametrize(
    "workflow, job", [*_macs("windows"), *_macs("linux"), *_macs("arm")]
)
def test_our_own_windows_and_linux_get_no_secret_and_leave_no_cache(workflow, job):
    assert job["runs-on"] in _LINUX and not _secrets(job)
    _check_what_all_of_them_keep(workflow, job)
    # Later runs on main and a release start from what is in the caches.
    assert "rust-cache" not in str(job)
    node = [s for s in job["steps"] if "setup-node" in str(s.get("uses"))]
    kept = [s["with"].get("cache", "") for s in node if "-arm" not in s.get("if", "")]
    assert set(kept) <= {"", "${{ !inputs.linux && 'npm' || '' }}"}


def test_every_job_of_ubuntu_latest_after_the_plan_can_run_on_our_linux():
    """Fault: a new job waits at GitHub while our machines are there."""
    jobs = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text("utf-8"))[
        "jobs"
    ]
    at_github = [n for n, job in jobs.items() if job["runs-on"] == "ubuntu-latest"]
    assert at_github == ["plan", "docs-check", "versions"]


def test_two_jobs_alone_may_sign_there():
    """The owner allowed these two, by hand, a release too, each with nothing beside it."""
    found = [param.id for param in _macs("mac_sign")]
    assert found == ["release-build-macos-release-tree", "release-build-macos-desktop"]


@pytest.mark.parametrize("workflow, job", list(_macs("mac_sign")))
def test_a_job_that_signs_there_takes_its_keys_away_again(workflow, job):
    assert job["runs-on"] == _SIGNS
    _check_what_all_of_them_keep(workflow, job)
    # The key of the updater cannot be taken back, so it goes to no Mac of a person.
    assert _secrets(job) and all(name.startswith("APPLE_") for name in _secrets(job))
    assert "inputs.mac_sign && 150" in job["timeout-minutes"]
    steps = job["steps"]
    keyed = [at for at, step in enumerate(steps) if _secrets(step)]
    for at in keyed:
        assert (
            steps[at]["run"].count("signing.py") == 1
            and "set -x" not in steps[at]["run"]
        )
    last = steps[keyed[-1] + 1]
    assert last["run"].endswith("signing.py clean") and last["if"].startswith(
        "always()"
    )
    caches = [s["with"] for s in steps if "rust-cache" in str(s.get("uses"))]
    assert all(cache.get("save-if") == "${{ !inputs.mac_sign }}" for cache in caches)


def test_no_other_words_choose_a_machine():
    """Fault: a label came from what a pull request, a branch or a setting says."""
    ours = _WAYS | _LINUX | {_SIGNS, _ARM}
    for path in sorted((ROOT / ".github/workflows").glob("*.yml")):
        for name, job in yaml.safe_load(path.read_text("utf-8"))["jobs"].items():
            on = str(job.get("runs-on", ""))
            github = re.fullmatch(r"(ubuntu|windows|macos)-[\w.-]+", on)
            cell = re.fullmatch(r"\$\{\{ matrix\.\w+ \}\}", on)
            assert github or cell or on in ours or "uses" in job, f"{path.stem} {name}"


def test_our_own_arm_machine_gets_main_and_releases_by_hand_alone():
    """docs: .github/workflows/README.md. The nights take GitHub's, so they never wait for ours."""
    path = ROOT / ".github/workflows/linux-arm.yml"
    told = yaml.safe_load(path.read_text("utf-8"))
    assert told[True].keys() == {"workflow_dispatch"}
    found = list(_macs("machine"))
    assert [param.id for param in found] == ["linux-arm-test"]
    workflow, job = found[0].values
    assert job["runs-on"] == _ARM and not _secrets(told)
    _check_what_all_of_them_keep(workflow, job)
    assert "".join(job["if"].split()) == "".join(
        """${{ !inputs.machine || github.ref == 'refs/heads/main'
        || startsWith(github.ref, 'refs/tags/v') }}""".split()
    )


@pytest.mark.parametrize(
    "label", ["mac", "mac_sign", "machine", "windows", "linux", "arm"]
)
@pytest.mark.parametrize(
    "path", sorted((ROOT / ".github/workflows").glob("*.yml")), ids=lambda p: p.stem
)
def test_only_a_start_by_hand_names_a_machine_of_ours(path, label):
    """A pull request of anybody runs the workflows too, and must find no label there."""
    text = path.read_text(encoding="utf-8")
    # YAML reads the word ``on`` as true.
    events = yaml.safe_load(text)[True]
    inputs = {
        name: said["inputs"]
        for name, said in events.items()
        if isinstance(said, dict) and said.get("inputs")
    }
    named = [name for name, those in inputs.items() if label in those]
    used = re.search(rf"inputs\.{label}\b", text)
    assert named == (["workflow_dispatch"] if used else [])
    assert all(inputs[name][label]["default"] == "" for name in named)
    assert "self-hosted" not in text
    # These run with the rights of the repository on what a stranger sent.
    assert not events.keys() & {"pull_request_target", "workflow_run", "issue_comment"}
