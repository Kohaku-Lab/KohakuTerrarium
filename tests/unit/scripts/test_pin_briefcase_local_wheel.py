"""``pin_briefcase_local_wheel.py``: an app is built with the wheel beside it."""

import tomllib

import pytest


@pytest.fixture
def pin(run, repo_root, tmp_path):
    """Pin a copy of the project; returns what each system then asks for."""

    def _pin(*wheels, project=None):
        path = tmp_path / "pyproject.toml"
        text = (repo_root / "pyproject.toml").read_text(encoding="utf-8")
        path.write_text(text if project is None else project, encoding="utf-8")
        folder = tmp_path / "wheels"
        folder.mkdir()
        for name in wheels:
            (folder / name).touch()
        for _ in range(2):
            args = ["--pyproject", path, "--wheel-dir", folder]
            assert run("pin_briefcase_local_wheel", *args) == 0
        app = tomllib.loads(path.read_text(encoding="utf-8"))["tool"]["briefcase"]
        app = app["app"]["kohakuterrarium"]
        return {
            name: [item for item in app[name]["requires"] if "[desktop]" in item]
            for name in ("macOS", "windows", "linux")
        }

    return _pin


def test_every_system_asks_for_the_version_of_the_wheel(pin):
    version = "2.0.0.dev20260601+abcdef0"
    asked = pin(f"kohakuterrarium-{version}-py3-none-any.whl", "other-1-py3-none.whl")
    wanted = [f"KohakuTerrarium[desktop]=={version}"]
    assert asked == {"macOS": wanted, "windows": wanted, "linux": wanted}


@pytest.mark.parametrize(
    ("wheels", "project", "reason"),
    [
        (["proxy_tools-0.1.0-py3-none-any.whl"], None, "no kohakuterrarium wheel"),
        (["kohakuterrarium-1-a.whl", "kohakuterrarium-2-a.whl"], None, "multiple"),
        (["kohakuterrarium-1-a.whl"], "[project]\n", "requirement found"),
    ],
    ids=["no-wheel", "two-versions", "no-requirement"],
)
def test_an_unclear_version_stops_the_build(pin, wheels, project, reason):
    with pytest.raises(SystemExit, match=reason):
        pin(*wheels, project=project)
