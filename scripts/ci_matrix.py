"""Choose the operating systems and Python versions one CI run covers.

GitHub gives an organisation few macOS runners at a time, so a pull request or
a push to main takes one macOS test job, and the scheduled run takes them all.
The matrices are printed as GitHub Actions outputs.
"""

import argparse
import json
from pathlib import Path

PYTHONS = ("3.12", "3.13", "3.14")
MACOS_DEFAULT_PYTHON = "3.13"
FULL_EVENTS = {"schedule", "workflow_dispatch"}
SHELLS = ("windows-latest", "ubuntu-22.04", "ubuntu-22.04-arm")
SHELL_PATHS = (
    "packaging/desktop/",
    "packaging/icons/",
    ".github/workflows/ci.yml",
    "scripts/ci_matrix.py",
)


def python_cells(event: str) -> list[dict[str, str]]:
    """Return the ``{os, python-version}`` cells of the test job."""
    cells = [("ubuntu-latest", version) for version in PYTHONS]
    # pythonnet (the pywebview Windows backend) has no 3.14 wheel.
    cells += [("windows-latest", version) for version in PYTHONS if version != "3.14"]
    macos = PYTHONS if event in FULL_EVENTS else (MACOS_DEFAULT_PYTHON,)
    cells += [("macos-latest", version) for version in macos]
    return [{"os": os, "python-version": version} for os, version in cells]


def shell_systems(event: str, changed: list[str] | None) -> list[str]:
    """Return the systems of the desktop-shell job.

    A pull request takes macOS only when it changes the shell; ``changed`` is
    None when the changed files are unknown, which counts as a change.
    """
    if event == "pull_request" and changed is not None:
        if not any(path.startswith(SHELL_PATHS) for path in changed):
            return list(SHELLS)
    return [*SHELLS, "macos-latest"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event", required=True)
    parser.add_argument(
        "--changed-files", type=Path, help="File with one changed path per line."
    )
    parser.add_argument("--github-output", type=Path, required=True)
    args = parser.parse_args()

    changed = None
    if args.changed_files is not None and args.changed_files.is_file():
        changed = args.changed_files.read_text(encoding="utf-8").split("\n")
    outputs = {
        "tests": python_cells(args.event),
        "shells": shell_systems(args.event, changed),
    }
    with args.github_output.open("a", encoding="utf-8") as handle:
        for name, value in outputs.items():
            line = f"{name}={json.dumps(value)}"
            print(line)
            handle.write(line + "\n")


if __name__ == "__main__":
    main()
