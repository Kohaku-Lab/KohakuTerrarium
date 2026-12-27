"""``bump_version.py``: the version stands the same in every file that carries it."""

import json
import re
import shutil
import tomllib

import pytest

FILES = {
    "project": "pyproject.toml",
    "package": "src/kohakuterrarium/__init__.py",
    "page": "src/kohakuterrarium-frontend/package.json",
    "lock": "src/kohakuterrarium-frontend/package-lock.json",
}


@pytest.fixture
def checkout(repo_root, tmp_path):
    """A copy of the files that carry the version."""
    for name in FILES.values():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(repo_root / name, tmp_path / name)
    return tmp_path


def _texts(root) -> dict[str, str]:
    return {k: (root / v).read_text(encoding="utf-8") for k, v in FILES.items()}


def _versions(root) -> set[str]:
    texts = _texts(root)
    project = tomllib.loads(texts["project"])
    lock = json.loads(texts["lock"])
    return {
        project["project"]["version"],
        project["tool"]["briefcase"]["version"],
        re.search(r'^__version__ = "(.*)"$', texts["package"], re.MULTILINE)[1],
        json.loads(texts["page"])["version"],
        lock["version"],
        lock["packages"][""]["version"],
    }


def test_the_repository_carries_one_version(repo_root):
    versions = _versions(repo_root)
    assert len({version.replace("-rc.", "rc") for version in versions}) == 1


@pytest.mark.parametrize(
    ("version", "code", "npm"),
    [
        ("9.8.7", "90807000", "9.8.7"),
        ("13.12.34", "131234000", "13.12.34"),
        ("9.0.0rc1", "89999100", "9.0.0-rc.1"),
    ],
)
def test_a_new_version_reaches_every_file_and_changes_nothing_else(
    run, checkout, version, code, npm
):
    before = _texts(checkout)
    assert run("bump_version", version, "--repo-root", checkout) == 0
    assert _versions(checkout) == {version, npm}
    after = _texts(checkout)
    android = tomllib.loads(after["project"])["tool"]["briefcase"]["app"]
    assert android["kohakuterrarium"]["android"]["version_code"] == code
    changed = {
        name: sum(a != b for a, b in zip(text.split("\n"), after[name].split("\n")))
        for name, text in before.items()
    }
    assert changed == {"project": 3, "package": 1, "page": 1, "lock": 2}
    assert {k: v.count("\n") for k, v in before.items()} == {
        k: v.count("\n") for k, v in after.items()
    }


def test_only_a_release_version_is_written(run, checkout):
    before = _texts(checkout)
    with pytest.raises(SystemExit, match="not a release version"):
        run("bump_version", "2.1.1.dev3", "--repo-root", checkout)
    assert _texts(checkout) == before
