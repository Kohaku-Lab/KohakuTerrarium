"""Choose the systems, Python versions and optional jobs of one CI run.

A pull request or a push to main runs every test on each system with one Python; the
scheduled runs and those by hand take every version, and Linux on ARM. GitHub gives an
organisation few macOS runners at a time, so the other versions on macOS come with
these alone.
A pull request takes the website job only when it can change the website. What changes
the docs, the website and the drawings alone takes only the jobs that read them.
The choices are printed as GitHub Actions outputs.
"""

import argparse
import json
import tomllib
from pathlib import Path

# The versions of Python that CI tests on each system.
PYTHONS = {
    "ubuntu-latest": ("3.12", "3.13", "3.14", "3.15"),
    "windows-latest": ("3.12", "3.13", "3.14", "3.15"),
    "macos-latest": ("3.12", "3.13", "3.14", "3.15"),
    # Where the runtime and the packages for it are built.
    "ubuntu-22.04-arm": ("3.13",),
}
# What a push takes; the rest comes with a full run.
AT_A_PUSH = ("ubuntu-latest", "windows-latest", "macos-latest")
MAIN_PYTHON = "3.13"
MACOS = "macos-latest"
# What no push takes, whatever it changes.
FULL_RUNS_ONLY = ("3.15",)
# How many jobs share the tests of one Python version, so that each ends in about
# eight minutes; see scripts/ci_parts.py.
PARTS = {
    "ubuntu-latest": 2,
    "windows-latest": 5,
    "macos-latest": 3,
    "ubuntu-22.04-arm": 2,
}
FULL_EVENTS = {"schedule", "workflow_dispatch"}
SHELLS = ("windows-latest", "ubuntu-22.04", "ubuntu-22.04-arm")
CI_PATHS = (".github/workflows/ci.yml", "scripts/ci_matrix.py")
SHELL_PATHS = ("packaging/desktop/", "packaging/icons/", *CI_PATHS)
# The website is built from the docs, the example recipes, the rules of the package
# repository and some files of the page of KT, and runs its code against KT.
SITE_PATHS = (
    "site/",
    "art/",
    "docs/",
    "examples/terrariums/",
    "packaging/linux/repository/",
    "src/kohakuterrarium/",
    "src/kohakuterrarium-frontend/src/design/",
    "src/kohakuterrarium-frontend/src/features/looks/",
    "src/kohakuterrarium-frontend/src/state/sessions/members/",
    *CI_PATHS,
)
# What can come out otherwise with another version of Python: how CI installs and
# tests, and the packages that these tables of pyproject.toml name.
EVERY_PYTHON_PATHS = (*CI_PATHS, ".github/actions/", "scripts/ci_")
PACKAGES = ("dependencies", "optional-dependencies", "requires-python")
PROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"
# What these hold runs nowhere in KT; the tests that read it are found by
# scripts/ci_parts.py.
BESIDE_THE_CODE = ("docs/", "site/", "art/")


def other_packages(before: Path | None) -> bool:
    """Return whether pyproject.toml asks for other packages than the one ``before``.

    One that cannot be read counts as other.
    """
    try:
        was, now = (
            tomllib.loads(file.read_text(encoding="utf-8"))["project"]
            for file in (before, PROJECT)
        )
    except (AttributeError, KeyError, OSError, ValueError):
        return True
    return any(was.get(name) != now.get(name) for name in PACKAGES)


def every_python(changed: list[str] | None, before: Path | None) -> bool:
    """Return whether a push has to take the other versions of Python too."""
    if changed is None or _names(changed, EVERY_PYTHON_PATHS):
        return True
    return PROJECT.name in changed and other_packages(before)


def python_cells(event: str, others: bool = False) -> list[dict[str, str]]:
    """Return the ``{os, python-version, part}`` cells of the test job.

    The systems of ``AT_A_PUSH`` run every test, on ``MAIN_PYTHON``. All the rest comes
    with a full run, and with ``others`` what :func:`_with_a_push` names. GitHub runs 20
    jobs of an organisation at once and takes the first ones first, so they come last.
    """
    full = event in FULL_EVENTS
    cells = [(system, MAIN_PYTHON) for system in AT_A_PUSH]
    cells += [
        (system, version)
        for system, versions in PYTHONS.items()
        for version in versions
        if (system, version) not in cells
        and (full or (others and _with_a_push(system, version)))
    ]
    return [
        {"os": os, "python-version": version, "part": f"{part}-of-{PARTS[os]}"}
        for os, version in cells
        for part in range(1, PARTS[os] + 1)
    ]


def _with_a_push(system: str, version: str) -> bool:
    """Return whether a push that needs other versions takes this one."""
    linux_or_windows = system in ("ubuntu-latest", "windows-latest")
    return linux_or_windows and version not in FULL_RUNS_ONLY


def touches(event: str, changed: list[str] | None, paths: tuple[str, ...]) -> bool:
    """Return whether a run must cover ``paths``.

    Only a pull request can leave them out; ``changed`` is None when the
    changed files are unknown, which counts as a change.
    """
    if event != "pull_request" or changed is None:
        return True
    return _names(changed, paths)


def _names(changed: list[str], paths: tuple[str, ...]) -> bool:
    return any(path.startswith(paths) for path in changed)


def shell_systems(event: str, changed: list[str] | None) -> list[str]:
    """Return the systems of the desktop-shell job.

    A pull request takes macOS only when it changes the shell.
    """
    if touches(event, changed, SHELL_PATHS):
        return [*SHELLS, "macos-latest"]
    return list(SHELLS)


def browser_systems(event: str) -> list[str]:
    """Return the systems whose jobs open a real browser."""
    arm = [system for system in PYTHONS if system.endswith("-arm")]
    return ["ubuntu-latest", *(arm if event in FULL_EVENTS else ())]


def what_runs(event: str, changed: list[str] | None, superseded: bool) -> str:
    """Return ``everything``, ``docs`` or ``nothing``.

    A change beside the code runs the jobs that read it, and nothing when a newer
    commit of main is there, whose run reads the same files.
    """
    paths = [path for path in changed or () if path]
    code = any(not path.startswith(BESIDE_THE_CODE) for path in paths)
    if event in FULL_EVENTS or not paths or code:
        return "everything"
    return "nothing" if superseded else "docs"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event", required=True)
    parser.add_argument(
        "--changed-files", type=Path, help="File with one changed path per line."
    )
    parser.add_argument(
        "--project-before", type=Path, help="The pyproject.toml before the change."
    )
    parser.add_argument(
        "--macos-only", action="store_true", help="For a run on a Mac of our own."
    )
    parser.add_argument(
        "--without-macos", action="store_true", help="Another run has its jobs."
    )
    parser.add_argument(
        "--superseded", action="store_true", help="For a push that is not the newest."
    )
    parser.add_argument("--github-output", type=Path, required=True)
    args = parser.parse_args()

    changed = None
    if args.changed_files is not None and args.changed_files.is_file():
        changed = args.changed_files.read_text(encoding="utf-8").split("\n")
    runs = what_runs(args.event, changed, args.superseded)
    outputs = {
        "runs": runs,
        "tests": python_cells(args.event, every_python(changed, args.project_before)),
        "shells": shell_systems(args.event, changed),
        "browsers": browser_systems(args.event),
        "site": runs != "nothing" and touches(args.event, changed, SITE_PATHS),
    }
    if args.macos_only or args.without_macos:
        there = [c for c in outputs["tests"] if (c["os"] == MACOS) is args.macos_only]
        shells = [os for os in outputs["shells"] if (os == MACOS) is args.macos_only]
        outputs |= {"tests": there, "shells": shells}
    if args.macos_only:
        outputs |= {"runs": "macos", "site": False}
    with args.github_output.open("a", encoding="utf-8") as handle:
        for name, value in outputs.items():
            line = f"{name}={value if name == 'runs' else json.dumps(value)}"
            print(line)
            handle.write(line + "\n")


if __name__ == "__main__":
    main()
