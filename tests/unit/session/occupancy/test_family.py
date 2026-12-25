"""Whoever changes a file beside a session holds the session too."""

import os

import pytest

import kohakuterrarium.session.occupancy.family as family_module
from kohakuterrarium.session.occupancy.family import (
    FamilyLease,
    acquire_family,
    family_identities,
)
from kohakuterrarium.session.occupancy.gate import GATE, ResourceReleaseError, try_fast

HELD = "legacy_enrolled"
UNCERTAIN = "legacy_release_uncertain"


def refusal(path):
    return try_fast(path, eligible=True).reason


def registered(*paths):
    return [GATE.snapshot(path).registered for path in paths]


@pytest.mark.parametrize(
    "suffix",
    [
        "-wal",
        "-shm",
        "-journal",
        ".drives",
        ".drives-wal",
        ".drives-shm",
        ".drives-journal",
        ".drives.split-intent.json",
        ".drives.split-intent.json.tmp",
    ],
)
@pytest.mark.parametrize("version", ["", ".v2", "-v4"])
def test_a_sidecar_holds_its_session_as_well(tmp_path, suffix, version):
    owner = tmp_path / f"s.kohakutr{version}"
    sidecar = tmp_path / f"{owner.name}{suffix}"
    lease = acquire_family([sidecar, sidecar], "test")
    try:
        assert refusal(owner) == refusal(sidecar) == HELD
        assert GATE.snapshot(owner).legacy_active == 1
    finally:
        lease.finish(source_released=True)
        lease.finish(source_released=True)
    assert registered(owner, sidecar) == [False, False]


@pytest.mark.parametrize(
    "name",
    [
        "notes.txt-wal",
        "x.kohakutr.backup",
        "x.kohakutr-wal.extra",
        "x.kohakutr.vx-wal",
        "x.kohakutr.drives-extra",
    ],
)
def test_another_name_stands_for_itself(tmp_path, name):
    path = tmp_path / name
    assert family_identities([path]) == (os.path.normcase(str(path.resolve())),)


def test_a_file_that_cannot_be_had_gives_the_others_back(tmp_path):
    first, last = tmp_path / "a.kohakutr", tmp_path / "z.kohakutr"
    try_fast(last, eligible=True).lease.finish(source_released=False)
    with pytest.raises(ResourceReleaseError):
        acquire_family([last, first], "test")
    assert registered(first) == [False]


def test_a_lease_that_cannot_be_kept_is_given_back(tmp_path, monkeypatch):
    paths = [tmp_path / "a.kohakutr", tmp_path / "z.kohakutr"]

    class FailSecond(list):
        def append(self, lease):
            if self:
                raise MemoryError("tracking failed")
            super().append(lease)

    class FailingFamily(FamilyLease):
        def __init__(self):
            super().__init__()
            self._leases = FailSecond()

    monkeypatch.setattr(family_module, "FamilyLease", FailingFamily)
    with pytest.raises(MemoryError, match="tracking failed"):
        acquire_family(paths, "test")
    assert registered(*paths) == [False, False]


def test_a_file_that_may_be_open_stays_taken_with_its_session(tmp_path):
    owner, sidecar = tmp_path / "x.kohakutr", tmp_path / "x.kohakutr-wal"
    lease = acquire_family([sidecar], "test")
    lease.finish(source_released=False)
    lease.finish(source_released=True)
    assert refusal(owner) == refusal(sidecar) == UNCERTAIN


def test_a_link_holds_the_session_at_both_ends(tmp_path):
    real, alias = tmp_path / "real.kohakutr-wal", tmp_path / "alias.kohakutr-wal"
    real.touch()
    try:
        alias.symlink_to(real)
    except OSError:
        pytest.skip("symlinks unavailable")
    lease = acquire_family([alias], "test")
    try:
        for path in (tmp_path / "real.kohakutr", tmp_path / "alias.kohakutr", real):
            assert refusal(path) == HELD
    finally:
        lease.finish(source_released=True)
