"""A reader of metadata has the file alone, or stands beside those who hold it."""

import threading
from contextlib import closing

import pytest

from kohakuterrarium.session.occupancy.gate import (
    GATE,
    REASON_FAST_ACTIVE,
    REASON_LEGACY_ENROLLED,
    REASON_LEGACY_RELEASE_UNCERTAIN,
    REASON_NOT_ELIGIBLE,
    REASON_OK,
    ResourceReleaseError,
    acquire_legacy,
    try_fast,
)
from kohakuterrarium.session.readonly import metadata as metadata_mod
from kohakuterrarium.session.readonly.candidate import (
    MetadataReadError,
    read_metadata_candidate,
)
from kohakuterrarium.session.store import SessionStore
from tests.helpers.waiting import wait_until_sync
from tests.unit.session.readonly.files import assert_idle, waits_for_its_holder


@pytest.mark.parametrize(
    ("eligible", "held", "reason"),
    [
        (True, None, REASON_OK),
        (False, None, REASON_NOT_ELIGIBLE),
        (True, "open", REASON_LEGACY_ENROLLED),
        (True, "perhaps", REASON_LEGACY_RELEASE_UNCERTAIN),
    ],
    ids=["idle", "not-eligible", "beside-another", "after-an-uncertain-close"],
)
def test_the_file_is_read_whoever_else_reads_it(session, eligible, held, reason):
    lease = acquire_legacy(session, "test") if held else None
    if held == "perhaps":
        lease.finish(source_released=False)
    result = read_metadata_candidate(session, eligible=eligible)
    assert (result.reason, result.meta["session_id"]) == (reason, "sess")
    if held == "open":
        lease.finish(source_released=True)
    if held != "perhaps":
        assert_idle(session)


def test_who_holds_the_file_alone_is_waited_for(session):
    def read():
        return read_metadata_candidate(session, eligible=True)

    with waits_for_its_holder(session, read) as results:
        [result] = results
        assert result.reason == REASON_FAST_ACTIVE
        assert result.meta["session_id"] == "sess"


def test_a_file_one_alone_may_still_hold_is_not_read(session):
    try_fast(session, eligible=True).lease.finish(source_released=False)
    with pytest.raises(ResourceReleaseError):
        read_metadata_candidate(session, eligible=True)


FAILED = OSError("failed")
LEFT_OPEN = RuntimeError("close failed")


@pytest.mark.parametrize(
    ("failing", "stage", "cause", "cleanup"),
    [
        (("open_read_table",), "sql", FAILED, ()),
        (("read_prefix",), "sql", FAILED, ()),
        (("dispose",), "resource", LEFT_OPEN, (LEFT_OPEN,)),
        (("read_prefix", "dispose"), "resource", FAILED, (LEFT_OPEN,)),
    ],
    ids=["open", "read", "close", "read-and-close"],
)
def test_a_failed_read_names_its_cause_and_whether_the_file_is_free(
    session, monkeypatch, failing, stage, cause, cleanup
):
    dispose = metadata_mod.dispose

    def fail(*args, **kwargs):
        raise FAILED

    def fail_to_close(handle):
        dispose(handle)
        raise LEFT_OPEN

    for name in failing:
        failure = fail_to_close if name == "dispose" else fail
        monkeypatch.setattr(metadata_mod, name, failure)
    with pytest.raises(MetadataReadError) as caught:
        read_metadata_candidate(session, eligible=True)
    assert (caught.value.stage, caught.value.cleanup_errors) == (stage, cleanup)
    assert caught.value.__cause__ is cause
    if cleanup:
        with pytest.raises(ResourceReleaseError):
            try_fast(session, eligible=True)
    else:
        assert_idle(session)


def test_an_interrupted_read_lets_go_of_the_file(session, monkeypatch):
    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(metadata_mod, "read_prefix", interrupt)
    with pytest.raises(KeyboardInterrupt):
        read_metadata_candidate(session, eligible=True)
    assert_idle(session)


def test_a_writer_waits_until_the_reader_has_closed_and_others_do_not(
    session, tmp_path, monkeypatch
):
    closing_now, release = threading.Event(), threading.Event()
    dispose, opened = metadata_mod.dispose, []

    def held(handle):
        closing_now.set()
        assert release.wait(10)
        return dispose(handle)

    def write():
        with closing(SessionStore(session)):
            opened.append(session)

    monkeypatch.setattr(metadata_mod, "dispose", held)
    reader = threading.Thread(
        target=lambda: read_metadata_candidate(session, eligible=True)
    )
    writer = threading.Thread(target=write)
    reader.start()
    try:
        assert closing_now.wait(10)
        writer.start()
        wait_until_sync(lambda: GATE.snapshot(session).legacy_pending == 1, timeout=10)
        with closing(SessionStore(tmp_path / "other.kohakutr")) as other:
            other.meta["x"] = 1
        assert not opened
    finally:
        release.set()
        reader.join(10)
        writer.join(10)
    assert opened
    assert_idle(session)
