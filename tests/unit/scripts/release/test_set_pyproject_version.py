"""``set_pyproject_version.py``: the version of a nightly, and where it is written."""

import subprocess
from datetime import date, datetime, timedelta, timezone

import pytest
from packaging.version import Version

from tests.helpers.scripts import load_script

script = load_script("scripts/set_pyproject_version.py")

RELEASED = date(2026, 12, 18)


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d")


@pytest.mark.parametrize(
    ("current", "follows"),
    [("2.1.1", "2.1.2"), ("2.0.0", "2.0.1"), ("10.4.9", "10.4.10")],
)
def test_a_nightly_is_newer_than_its_release_and_older_than_the_next(current, follows):
    days = {_today()}
    version = script.nightly(current)
    # Only the date: PyPI refuses a version with a "+local" part.
    assert version in {f"{follows}.dev{day}" for day in days | {_today()}}
    assert Version(current) < Version(version) < Version(follows)


def test_a_nightly_after_a_candidate_is_older_than_the_next_one_and_the_release():
    days = {_today()}
    version = script.nightly("3.0.0rc1")
    assert version in {f"3.0.0rc2.dev{day}" for day in days | {_today()}}
    assert Version("3.0.0rc1") < Version(version) < Version("3.0.0rc2")


def test_a_version_that_is_none_has_no_nightly():
    with pytest.raises(SystemExit):
        script.nightly("not-a-version")


@pytest.mark.parametrize(
    ("version", "code"),
    [
        ("2.2.7", 20207000),
        ("2.2.8.dev20261218", 20207001),
        ("2.2.8.dev20261220", 20207003),
        ("2.2.8.dev20261231", 20207014),
        ("2.2.8.dev20270101", 20207015),
        (f"2.2.8.dev{RELEASED + timedelta(days=998):%Y%m%d}", 20207999),
        ("2.2.8", 20208000),
        ("10.4.9", 100409000),
        ("3.0.0rc1", 29999100),
        ("3.0.0rc2.dev20261218", 29999101),
        ("3.0.0rc2.dev20270326", 29999199),
        ("3.0.0rc2", 29999200),
        ("3.0.0", 30000000),
    ],
)
def test_android_installs_a_nightly_over_its_release_and_under_the_next(version, code):
    assert script.android_version_code(version, RELEASED) == str(code)


@pytest.mark.parametrize(
    ("version", "released"),
    [
        (f"2.2.8.dev{RELEASED + timedelta(days=999):%Y%m%d}", RELEASED),
        ("2.2.8.dev20261217", RELEASED),
        ("2.3.0.dev20261220", RELEASED),
        ("2.2.8.dev20261220", None),
        ("2.2.8rc10", None),
        ("3.0.0rc2.dev20270327", RELEASED),
        ("3.0.0rc1.dev20261220", RELEASED),
        ("2.2.8.dev5", RELEASED),
    ],
    ids=[
        *("codes-used-up", "before", "no-patch", "no-release", "tenth-candidate"),
        *("codes-of-a-candidate-used-up", "before-the-first-candidate", "no-date"),
    ],
)
def test_a_version_android_cannot_order_is_refused(version, released):
    with pytest.raises(SystemExit):
        script.android_version_code(version, released)


@pytest.fixture
def checkout(tmp_path, monkeypatch):
    """A repository whose release v2.2.7 was tagged on ``RELEASED``."""
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nversion = "2.2.7"\n[tool.briefcase]\nversion = "2.2.7"\n'
        'version_code = "20207000"\n',
        encoding="utf-8",
    )
    init = tmp_path / script.INIT_PY
    init.parent.mkdir(parents=True)
    init.write_text('"""KT."""\n\n__version__ = "2.2.7"\n', encoding="utf-8")
    monkeypatch.setattr(script, "PYPROJECT", tmp_path / "pyproject.toml")
    monkeypatch.setattr(script, "REPO_ROOT", tmp_path)
    monkeypatch.setenv("GIT_COMMITTER_DATE", f"{RELEASED}T12:00:00")
    name = ["-c", "user.name=CI", "-c", "user.email=ci@example.test"]
    for args in (["init"], ["commit", "--allow-empty", "-m", "x"], ["tag", "v2.2.7"]):
        subprocess.run(
            ["git", *name, *args], cwd=tmp_path, check=True, capture_output=True
        )
    return tmp_path


@pytest.mark.parametrize(
    ("args", "code"),
    [(["write"], "20207000"), ([], "20207000"), (["android"], "20207003")],
    ids=["write", "bare", "android"],
)
def test_a_version_is_written_everywhere_it_is_told(checkout, monkeypatch, args, code):
    version = "2.2.8.dev20261220"
    monkeypatch.setattr(script.sys, "argv", ["set", *args, version])
    assert script.main() == 0
    assert script.read() == version
    text = (checkout / "pyproject.toml").read_text(encoding="utf-8")
    assert text.count(f'\nversion = "{version}"') == 2
    assert f'version_code = "{code}"' in text
    # What the server and the lab tell about themselves.
    init = (checkout / script.INIT_PY).read_text(encoding="utf-8")
    assert init == f'"""KT."""\n\n__version__ = "{version}"\n'


def test_a_nightly_between_the_version_of_a_release_and_its_tag(checkout, monkeypatch):
    """The day before a release has the first code after it."""
    monkeypatch.setattr(script.sys, "argv", ["set", "write", "2.2.8"])
    script.main()
    monkeypatch.setattr(script.sys, "argv", ["set", "android", "2.2.9.dev20261220"])
    assert script.main() == 0
    text = (checkout / "pyproject.toml").read_text(encoding="utf-8")
    assert 'version_code = "20208001"' in text


@pytest.mark.parametrize(
    ("version", "tag"),
    [("2.4.8.dev20261220", "v2.4.7"), ("3.0.0rc2.dev20261220", "v3.0.0rc1")],
)
def test_a_nightly_of_a_release_without_a_tag_stops_the_build(
    checkout, monkeypatch, version, tag
):
    monkeypatch.setattr(script.sys, "argv", ["set", "android", version])
    with pytest.raises(SystemExit, match=tag):
        script.main()
    assert script.read() == "2.2.7"
