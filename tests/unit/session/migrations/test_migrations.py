"""Which file of a session is opened, and how one of an older format is converted."""

from functools import partial
from pathlib import Path

import pytest
from kohakuvault import KVault

from kohakuterrarium.session import migrations
from kohakuterrarium.session.migrations import (
    MAX_SUPPORTED_VERSION,
    MIGRATORS,
    discover_versions,
    ensure_latest_version,
    migrate,
    path_for_version,
)


def make(path, version=None):
    vault = KVault(path, table="meta")
    vault.enable_auto_pack()
    if version is not None:
        vault["format_version"] = version
    vault.close()
    return path


@pytest.fixture
def bare(tmp_path):
    return tmp_path / "a.kohakutr"


@pytest.fixture
def steps(monkeypatch):
    """Converters that only note what they made."""
    made = []

    def convert(version, source, target):
        make(target, version)
        made.append((Path(source).name, Path(target).name))

    for step in ((1, 2), (2, 4)):
        monkeypatch.setitem(MIGRATORS, step, partial(convert, step[1]))
    return made


@pytest.mark.parametrize(
    "path, version, name",
    [
        ("a.kohakutr", 1, "a.kohakutr"),
        ("a.kohakutr", 2, "a.kohakutr.v2"),
        ("a.kohakutr", 3, "a.kohakutr.v3"),
        ("a.kohakutr.v2", 3, "a.kohakutr.v3"),
        (Path("a.kohakutr.v2"), 1, "a.kohakutr"),
        ("a.kohakutr.v3", 4, "a.kohakutr-v4"),
    ],
)
def test_the_file_of_a_version(path, version, name):
    assert path_for_version(path, version) == Path(name)


def test_the_newest_file_comes_first(bare):
    assert discover_versions(bare) == []
    make(bare)
    newer = [bare.with_name(f"a.kohakutr.v{version}") for version in (2, 3)]
    for path in newer:
        path.touch()
    assert discover_versions(bare) == [(3, newer[1]), (2, newer[0]), (1, bare)]


def test_the_bare_file_comes_before_a_retired_one_of_its_version(bare):
    make(bare, 2)
    retired = make(bare.with_name("a.kohakutr.v2"), 2)
    assert discover_versions(bare) == discover_versions(retired) == [(2, bare)]


def test_a_file_that_cannot_be_asked_counts_as_the_oldest(bare, monkeypatch):
    def fail(*_, **__):
        raise RuntimeError("probe failed")

    make(bare, 3)
    monkeypatch.setattr(migrations, "read_session_meta", fail)
    assert discover_versions(bare) == [(1, bare)]


def test_what_cannot_be_converted_is_refused(bare):
    with pytest.raises(FileNotFoundError):
        migrate(bare, 2)
    make(bare)
    with pytest.raises(ValueError, match="No migrator"):
        migrate(bare, 99)
    future = make(bare.with_name("a.kohakutr.v5"), 5)
    with pytest.raises(ValueError, match="exceeds supported"):
        migrate(future, 2)


def test_every_step_runs_once(bare, steps):
    make(bare)
    newest = bare.with_name("a.kohakutr-v4")
    assert ensure_latest_version(bare) == newest
    names = ["a.kohakutr", "a.kohakutr.v2", "a.kohakutr-v4"]
    assert steps == list(zip(names, names[1:]))
    assert migrate(bare, 4) == newest
    assert len(steps) == 2


def test_a_file_that_is_there_already_is_kept(bare, steps):
    make(bare)
    existing = make(bare.with_name("a.kohakutr.v2"), 2)
    assert migrate(bare, 2) == migrate(existing, 2) == existing
    assert steps == []


@pytest.mark.parametrize("deletable", [True, False])
def test_a_failed_step_leaves_no_half_file(bare, monkeypatch, deletable):
    make(bare)
    half = bare.with_name("a.kohakutr.v2")
    unlink = Path.unlink

    def fail(source, target):
        Path(target).write_bytes(b"half")
        raise RuntimeError("no space")

    def refuse(path, *args, **kwargs):
        if path == half:
            raise OSError("denied")
        return unlink(path, *args, **kwargs)

    monkeypatch.setitem(MIGRATORS, (1, 2), fail)
    if not deletable:
        monkeypatch.setattr(Path, "unlink", refuse)
    with pytest.raises(RuntimeError, match="no space"):
        migrate(bare, 2)
    assert half.exists() is not deletable
    assert discover_versions(bare)[-1] == (1, bare)


def test_a_newest_a_missing_and_a_future_file(bare):
    assert ensure_latest_version(bare) == bare
    newest = bare.with_name(f"a.kohakutr-v{MAX_SUPPORTED_VERSION}")
    make(newest, MAX_SUPPORTED_VERSION)
    assert ensure_latest_version(newest) == newest
    bare.with_name("b.kohakutr-v999").touch()
    with pytest.raises(ValueError):
        ensure_latest_version(bare.with_name("b.kohakutr-v999"))
