"""The catalog names the built-in kinds of Drives without loading the engine."""

from kohakuterrarium.studio.catalog.builtins import (
    list_builtin_drive_registration_entries,
)
from kohakuterrarium.terrarium.drive.goal import GoalDriveRegistration
from kohakuterrarium.terrarium.drive.registration.registration import (
    GenericDriveRegistration,
)


def test_the_built_in_drives_are_told_as_they_are():
    told = {entry["name"]: entry for entry in list_builtin_drive_registration_entries()}
    for registration in (GenericDriveRegistration(), GoalDriveRegistration()):
        real = registration.descriptor()
        entry = told.pop(real.name)
        assert (entry["kind"], entry["schema_version"], entry["description"]) == (
            real.kind,
            real.schema_version,
            real.description,
        )
    assert told == {}
