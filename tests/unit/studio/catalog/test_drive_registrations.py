"""Kinds of Drives that packages bring: a name that is taken, and code that is missing."""

import json

import pytest

from kohakuterrarium.packages.locations import packages_dir
from kohakuterrarium.studio.catalog import drive_registrations as dr
from kohakuterrarium.terrarium.drive.errors import DriveValidationError


def _package(name: str, brings: str) -> None:
    """An installed package with a registration ``brings`` whose code is not there."""
    entry = {"name": brings, "kind": brings, "module": "ghost.nope", "class": "C"}
    folder = packages_dir() / name
    folder.mkdir(parents=True)
    (folder / "kohaku.yaml").write_text(
        json.dumps({"name": name, "drive_registrations": [entry]})
    )


@pytest.mark.parametrize("packages", [{"a": "custom", "b": "custom"}, {"a": "goal"}])
def test_two_registrations_of_one_name_are_refused(packages):
    for name, brings in packages.items():
        _package(name, brings)
    with pytest.raises(DriveValidationError, match="duplicate drive registration name"):
        dr.list_drive_registrations()


@pytest.mark.parametrize("enabled, loaded", [(set(), None), ({"custom"}, False)])
def test_code_that_is_missing_is_told_once_it_is_switched_on(enabled, loaded):
    _package("kit", "custom")
    rows = dr.list_drive_registrations_status(enabled)
    [custom] = [row for row in rows if row["name"] == "custom"]
    assert (custom["enabled"], custom["loaded"]) == (bool(enabled), loaded)
    assert bool(custom["error"]) is bool(enabled)
