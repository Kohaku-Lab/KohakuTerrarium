"""Values of the drive settings that are refused when they are made."""

import pytest

from kohakuterrarium.terrarium.drive.config import (
    DriveRetryConfig,
    DriveRuntimeConfig,
    DriveRuntimeSpec,
    default_registrations,
)
from kohakuterrarium.terrarium.drive.errors import DriveValidationError
from kohakuterrarium.terrarium.drive.config import validate_runtime_selection


@pytest.mark.parametrize(
    "kind, values, named",
    [
        (DriveRuntimeConfig, {"max_active_per_creature": 0}, "max_active_per_creature"),
        (DriveRuntimeConfig, {"max_pending_per_graph": True}, "max_pending_per_graph"),
        (DriveRuntimeConfig, {"spec_max_bytes": 0}, "spec_max_bytes"),
        (DriveRuntimeConfig, {"retry": {"max_attempts": 3}}, "retry"),
        (DriveRetryConfig, {"max_attempts": 0}, "max_attempts"),
        (DriveRetryConfig, {"initial_backoff_s": 9, "max_backoff_s": 5}, "max_backoff"),
        (DriveRetryConfig, {"jitter": 1.5}, "jitter"),
        (DriveRetryConfig, {"jitter": -0.1}, "jitter"),
        (DriveRuntimeSpec, {"registrations": ()}, "registrations"),
    ],
)
def test_a_value_that_makes_no_sense_is_refused(kind, values, named):
    if kind is DriveRuntimeSpec:
        values = {"config": DriveRuntimeConfig(enabled=True), **values}
    with pytest.raises(DriveValidationError, match=named):
        kind(**values)


def test_every_engine_gets_registrations_of_its_own():
    first, second = default_registrations(), default_registrations()
    assert [one.name for one in first] == ["generic", "goal"]
    assert first[0] is not second[0]


class TestRuntimeSelection:

    def test_enabled_with_no_registrations_rejected(self):
        with pytest.raises(DriveValidationError, match="no registrations"):
            validate_runtime_selection(DriveRuntimeConfig(enabled=True), [])

    def test_disabled_with_no_registrations_ok(self):
        validate_runtime_selection(DriveRuntimeConfig(enabled=False), [])


class TestRuntimeSpec:

    def test_enabled_without_registrations_rejected(self):
        with pytest.raises(DriveValidationError, match="no registrations"):
            DriveRuntimeSpec(config=DriveRuntimeConfig(enabled=True), registrations=())

    def test_bad_persistence_rejected(self):
        with pytest.raises(DriveValidationError, match="persistence must be one of"):
            DriveRuntimeSpec(config=DriveRuntimeConfig(), persistence="maybe")
