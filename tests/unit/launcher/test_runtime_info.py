"""What the shell shows about the release trees, and its repair."""

import json

import pytest

from kohakuterrarium.launcher import (
    paths,
    repair,
    runtime_info,
    tree_ops,
    update_runner,
)


def _install(version: str, *, active: bool = False) -> None:
    paths.site_packages_dir(paths.version_dir(version)).mkdir(parents=True)
    if active:
        tree_ops.write_active_pointer(version, build_id=f"b-{version}")


def test_an_empty_runtime_has_nothing_to_show(cfg_home):
    assert runtime_info.describe() == {
        "active": None,
        "installed": [],
        "bundled": None,
        "bundled_newer": False,
        "runtime_dir": str(paths.runtime_dir()),
        "package": None,
    }


@pytest.mark.parametrize(
    ("active", "newer"),
    [("2.0.0.dev5+abc", True), ("2.2.1.dev11", False), ("2.2.1", False), (None, True)],
    ids=["older", "same", "newer", "none"],
)
def test_the_active_release_is_marked_and_compared_with_the_shipped_one(
    ship, active, newer
):
    ship("2.2.1.dev11")
    _install("1.0.0")
    if active:
        _install(active, active=True)

    info = runtime_info.describe()

    assert info["bundled"] == "2.2.1.dev11" and info["bundled_newer"] is newer
    marked = {item["version"]: item["active"] for item in info["installed"]}
    assert marked == ({"1.0.0": False, active: True} if active else {"1.0.0": False})
    if active:
        assert info["active"]["version"] == active
        assert info["active"]["build_id"] == f"b-{active}"


def test_the_shipped_release_one_went_back_from_does_not_come_at_the_next_start(ship):
    ship("2.2.1.dev11")
    _install("1.0.0")
    _install("2.2.1.dev11", active=True)
    assert update_runner.rollback().version == "1.0.0"
    assert runtime_info.describe()["bundled_newer"] is False


def test_a_repair_replaces_every_release_with_the_shipped_one(ship, capsys):
    _install("2.0.0.dev5+abc", active=True)
    ship("2.2.1.dev11")

    assert repair.main() == 0

    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    percents = [line["percent"] for line in lines[:-1]]
    assert lines[0]["phase"] == "extract"
    assert percents == sorted(percents) and percents[-1] == 100
    assert lines[-1] == {"ok": True, "version": "2.2.1.dev11", "error": None}
    assert tree_ops.read_active_pointer().version == "2.2.1.dev11"
    kept = [entry.name for entry in paths.versions_dir().iterdir()]
    assert kept == ["2.2.1.dev11"]


def test_a_repair_with_nothing_to_install_tells_why(cfg_home, web, capsys):
    web.serve(
        "https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/"
        "manifests-stable/stable.json",
        b"<html>",
    )
    assert repair.main() == 1
    last = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert last["ok"] is False and last["error"]
