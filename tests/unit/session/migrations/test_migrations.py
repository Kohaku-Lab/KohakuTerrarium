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
from kohakuterrarium.session.migrations.converting import (
    PHASES,
    Standing,
    reading_first,
)
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.sessions.live.run_classes import read_last_run
from kohakuterrarium.utils.progress import progress_sink
from tests.helpers.sessions.session_formats import store_whole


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


def _told(reports):
    standing, out = Standing(), []
    for report in reports:
        standing.report(*report)
        out.append((standing.phase, standing.done, standing.converts))
    return out


@pytest.mark.parametrize(
    "reports, last",
    [
        # Files are opened between two steps: it still converts.
        (
            [("reading", 20, 100), ("opening", None, None)],
            ("reading", 20, True),
        ),
        # An older machine begins anew with every step.
        (
            [("migrating", 9, 9), ("migrating", 1, 9), ("compacting", None, None)],
            ("compacting", 100, True),
        ),
        ([("copying", 25, 100), ("loading", None, None)], ("loading", None, False)),
        # The next session of a team is not done already.
        (
            [("compacting", 88, 100), ("loading", None, None), ("reading", 0, 100)],
            ("reading", 0, True),
        ),
        ([("opening", None, None)], ("opening", None, False)),
    ],
)
def test_how_far_a_conversion_is_for_all_who_wait(reports, last):
    assert _told(reports)[-1] == last


@pytest.mark.parametrize("version", [2, 3])
def test_the_share_that_is_done_grows_through_every_step(tmp_path, version):
    """Fault caught: a step whose share begins below that of the one before, or that says
    nothing for long."""
    path = tmp_path / "s.kohakutr"
    store = SessionStore(path)
    store.init_meta("s", "agent", "/p", "/w", ["a"])
    for turn in range(1, 301):
        for kind in ("user_input", "user_message", "text"):
            words = {"content": f"{kind} {turn}"}
            store.append_event("a", kind, words, turn_index=turn, branch_id=1)
    store.close()
    store_whole(path, version)
    reports = []
    with progress_sink(lambda *report: reports.append(report)):
        with reading_first(path):
            read_last_run(path)
        ensure_latest_version(str(path))
    shares = [done for phase, done, _ in reports if phase in PHASES]
    assert shares == sorted(shares)
    assert shares[0] == 0
    steps = {phase for phase, *_ in reports}
    assert steps >= PHASES
    # Reading the old file is a part of it, and so is each half of the migration.
    assert any(0 < share <= 25 for share in shares)
    assert any(28 < share <= 75 for share in shares)


def test_a_newest_a_missing_and_a_future_file(bare):
    assert ensure_latest_version(bare) == bare
    newest = bare.with_name(f"a.kohakutr-v{MAX_SUPPORTED_VERSION}")
    make(newest, MAX_SUPPORTED_VERSION)
    assert ensure_latest_version(newest) == newest
    bare.with_name("b.kohakutr-v999").touch()
    with pytest.raises(ValueError):
        ensure_latest_version(bare.with_name("b.kohakutr-v999"))
