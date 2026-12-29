"""``scripts/shell_version.py``: a person is asked for a new app only when it is a new one."""

import json
import subprocess

import pytest
import yaml

from tests.helpers.scripts import ROOT, load_script

shell_version = load_script("scripts/shell_version.py")
TAURI = ROOT / "packaging/desktop/src-tauri"
APP, NOTES = "packaging/desktop/src-tauri/src/a.rs", "packaging/desktop/src-tauri/a.md"
# Tag, the version in pyproject, the file changed for it, and the app it runs in.
HISTORY = [
    ("v2.0.0", "2.0.0", APP, "2.0.0"),
    ("v2.0.1", "2.0.1", "src/kohakuterrarium/api/a.py", "2.0.0"),
    ("nightly-20270105", "2.0.1", "src/kohakuterrarium/launcher/a.py", None),
    ("nightly-20270106", "2.0.1", NOTES, "2.0.2.dev20270105"),
    ("v2.0.2", "2.0.2", "src/kohakuterrarium/api/a.py", "2.0.2.dev20270105"),
    ("v2.0.10", "2.0.10", APP, "2.0.10"),
    ("v2.0.11", "2.0.11", NOTES, "2.0.10"),
]


def _git(root, *command):
    who = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    subprocess.run(["git", *who, *command], cwd=root, check=True, capture_output=True)


def test_an_app_keeps_its_version_until_one_of_its_files_changes(tmp_path):
    _git(tmp_path, "init")
    for tag, version, file, app in HISTORY:
        (tmp_path / "pyproject.toml").write_text(f'version = "{version}"\n')
        changed = tmp_path / file
        changed.parent.mkdir(parents=True, exist_ok=True)
        changed.write_text(tag)
        _git(tmp_path, "add", ".")
        _git(tmp_path, "commit", "-m", tag)
        # A nightly is tagged when it is there, a release before it is built.
        nightly = tag.removeprefix("nightly-")
        built = f"2.0.2.dev{nightly}" if nightly != tag else version
        if nightly == tag:
            _git(tmp_path, "tag", tag)
        assert shell_version.changed_in(built, tmp_path) == (app or built)
        _git(tmp_path, "tag", "-f", tag)
    _git(tmp_path, "clone", "--depth", "1", tmp_path.as_uri(), str(tmp_path / "part"))
    with pytest.raises(SystemExit, match="shallow"):
        shell_version.changed_in("2.0.11", tmp_path / "part")


def test_every_file_the_app_is_built_of_counts():
    def named(part):
        if isinstance(part, dict | list):
            for one in part.values() if isinstance(part, dict) else part:
                yield from named(one)
        elif isinstance(part, str) and part and (TAURI / part).exists():
            yield (TAURI / part).resolve().relative_to(ROOT).as_posix()

    files = set(named(json.loads((TAURI / "tauri.conf.json").read_text("utf-8"))))
    parts = tuple(f"{part}/" for part in shell_version.PARTS)
    made = "packaging/desktop/stage/"
    assert "packaging/desktop/shell" in files
    assert [f for f in files if not f"{f}/".startswith((*parts, made))] == []
    assert [part for part in shell_version.PARTS if not (ROOT / part).exists()] == []


def test_every_package_of_a_release_says_which_app_belongs_to_it():
    release = yaml.safe_load(
        (ROOT / ".github/workflows/release.yml").read_text("utf-8")
    )
    builds = ("python -m build", "build_release_tree.py --only install")
    for name, job in release["jobs"].items():
        ran = "\n".join(str(step.get("run")) for step in job.get("steps", []))
        for build in builds:
            if build in ran:
                assert "shell_version.py write" in ran.split(build)[0], name
