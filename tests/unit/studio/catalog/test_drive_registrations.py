"""Unit tests for :mod:`kohakuterrarium.studio.catalog.drive_registrations`.

Behavior asserts on the catalog aggregator: builtin (``generic`` + ``goal``) +
installed descriptor discovery (no implementation import at scan time),
duplicate-name hard error, duplicate-kind surfaced as a catalog conflict, and
explicit validate resolving the import target with a load status. Installed
package registrations use a neutral ``custom`` name so they never collide with
the builtin ``goal``.
"""

import pytest

from kohakuterrarium.studio.catalog import drive_registrations as dr
from kohakuterrarium.terrarium.drive.errors import DriveValidationError
from kohakuterrarium.terrarium.drive.registration.registration import (
    DriveRegistrationDescriptor,
)


class FakeConfigurableRegistration:
    """A resolvable package registration with an injectable option (R1-17)."""

    name = "cfg"
    kind = "cfg"
    schema_version = 1

    def __init__(self):
        self.mode = "default"

    def descriptor(self):
        return DriveRegistrationDescriptor(
            name="cfg",
            kind="cfg",
            schema_version=1,
            option_defaults={"mode": "default"},
            option_schema={"mode": {"type": "str", "choices": ["default", "fast"]}},
        )

    def configure(self, options):
        self.mode = options["mode"]


def _cfg_pkg():
    return _pkg(
        "kt-biome",
        [
            {
                "name": "cfg",
                "kind": "cfg",
                "module": __name__,
                "class": "FakeConfigurableRegistration",
                "option_defaults": {"mode": "default"},
                "option_schema": {
                    "mode": {"type": "str", "choices": ["default", "fast"]}
                },
            }
        ],
    )


def _patch(monkeypatch, packages):
    monkeypatch.setattr(dr, "list_packages", lambda: packages)


def _pkg(pkg_name, entries):
    return {"name": pkg_name, "drive_registrations": entries}


class TestInstalledDescriptors:

    def test_duplicate_name_across_packages_is_hard_error(self, monkeypatch):
        _patch(
            monkeypatch,
            [
                _pkg(
                    "a",
                    [{"name": "custom", "kind": "custom", "module": "m", "class": "C"}],
                ),
                _pkg(
                    "b",
                    [{"name": "custom", "kind": "custom", "module": "m", "class": "C"}],
                ),
            ],
        )
        with pytest.raises(
            DriveValidationError, match="duplicate drive registration name 'custom'"
        ):
            dr.installed_descriptors()

    def test_malformed_entry_skipped(self, monkeypatch):
        _patch(
            monkeypatch,
            [
                _pkg(
                    "p",
                    [
                        {"name": "bad"},
                        {"name": "ok", "kind": "ok", "module": "m", "class": "C"},
                    ],
                )
            ],
        )
        # 'bad' has no module/class -> logged + skipped; 'ok' survives.
        assert [d.name for d in dr.installed_descriptors()] == ["ok"]


class TestListDriveRegistrations:

    def test_kind_conflict_is_flagged_not_raised(self, monkeypatch):
        # An installed registration claiming kind 'generic' collides with the
        # builtin generic kind -> both surfaced as conflicts, no exception.
        _patch(
            monkeypatch,
            [
                _pkg(
                    "shadow",
                    [{"name": "gen2", "kind": "generic", "module": "m", "class": "C"}],
                )
            ],
        )
        entries = dr.list_drive_registrations()
        by_name = {e["name"]: e for e in entries}
        assert by_name["generic"]["conflict"] is True
        assert by_name["gen2"]["conflict"] is True
        assert "shadow/gen2" in by_name["generic"]["conflict_reason"]

    def test_name_conflict_with_builtin_is_hard_error(self, monkeypatch):
        _patch(
            monkeypatch,
            [
                _pkg(
                    "evil",
                    [
                        {
                            "name": "goal",
                            "kind": "goal",
                            "module": "m",
                            "class": "C",
                        }
                    ],
                )
            ],
        )
        # A package cannot shadow the builtin ``goal`` name (design §8.2).
        with pytest.raises(
            DriveValidationError, match="duplicate drive registration name 'goal'"
        ):
            dr.list_drive_registrations()


class TestInstantiate:

    def test_injects_options_into_package_registration(self, monkeypatch):
        # R1-17: a non-default option changes the resolved registration behavior.
        _patch(monkeypatch, [_cfg_pkg()])
        reg = dr.instantiate_registration("cfg", {"mode": "fast"})
        assert reg.mode == "fast"

    def test_unknown_option_is_rejected(self, monkeypatch):
        _patch(monkeypatch, [_cfg_pkg()])
        with pytest.raises(DriveValidationError, match="unknown option"):
            dr.instantiate_registration("cfg", {"bogus": 1})


class TestStatus:

    def test_disabled_installed_is_not_imported(self, monkeypatch):
        # A disabled registration is discoverable but never imported (§8.2):
        # loaded stays None even though the module path is bogus.
        _patch(
            monkeypatch,
            [
                _pkg(
                    "kt-biome",
                    [
                        {
                            "name": "custom",
                            "kind": "custom",
                            "module": "ghost.nope",
                            "class": "C",
                        }
                    ],
                )
            ],
        )
        entries = dr.list_drive_registrations_status(set())  # nothing enabled
        custom = next(e for e in entries if e["name"] == "custom")
        assert custom["enabled"] is False
        assert custom["loaded"] is None

    def test_enabled_broken_registration_reports_error(self, monkeypatch):
        _patch(
            monkeypatch,
            [
                _pkg(
                    "ghost",
                    [
                        {
                            "name": "custom",
                            "kind": "custom",
                            "module": "ghost.nope",
                            "class": "C",
                        }
                    ],
                )
            ],
        )
        entries = dr.list_drive_registrations_status({"custom"})
        custom = next(e for e in entries if e["name"] == "custom")
        assert custom["enabled"] is True
        assert custom["loaded"] is False
        assert custom["error"]
