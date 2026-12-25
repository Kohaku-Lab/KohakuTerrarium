"""Every way to read the metadata of a file gives the same and writes nothing."""

import logging
import sqlite3
from contextlib import closing

import pytest
from kohakuvault.errors import KohakuVaultError

from kohakuterrarium.session.occupancy.gate import GATE, ResourceReleaseError
from kohakuterrarium.session.readonly import metadata as metadata_mod
from kohakuterrarium.session.readonly.candidate import (
    MetadataReadError,
    read_metadata_candidate,
)
from kohakuterrarium.session.readonly.metadata import (
    MetaDecodeError,
    read_session_meta,
    read_strict_session_meta,
)
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.version import (
    FORMAT_VERSION,
    detect_format_version,
)
from tests.unit.session.readonly.files import NESTED, assert_idle, damage, family


def _alone(path, **options):
    return read_metadata_candidate(path, eligible=True, **options).meta


def _beside(path, **options):
    return read_metadata_candidate(path, **options).meta


READERS = {
    "lenient": read_session_meta,
    "strict": read_strict_session_meta,
    "alone": _alone,
    "beside": _beside,
}
every_reader = pytest.mark.parametrize("read", READERS.values(), ids=READERS)
# Those that leave out what is damaged.
lenient_reader = pytest.mark.parametrize(
    "read", [read_session_meta, _alone, _beside], ids=["lenient", "alone", "beside"]
)


@every_reader
@pytest.mark.parametrize("spelled", ["path", "relative", "uri"])
def test_a_closed_file_is_read_and_left_as_it_is(
    session, monkeypatch, caplog, read, spelled
):
    monkeypatch.chdir(session.parent)
    caplog.set_level(logging.DEBUG)
    before = family(session)
    asked = {"path": session, "relative": session.name, "uri": session.as_uri()}
    meta = read(asked[spelled])
    assert (meta["session_id"], meta["nested"]) == ("sess", NESTED)
    assert meta["raw"] == b"\x00\xff payload" and "missing" not in meta
    after = family(session)
    assert after[session.name] == before[session.name]
    # A strict read is the first step of opening the file to write.
    assert read is read_strict_session_meta or after == before
    assert "汉字" not in caplog.text, "what a session holds is no matter of the log"
    assert_idle(session)


@every_reader
def test_what_a_writer_in_this_process_wrote_is_seen(session, read):
    with closing(SessionStore(session)) as store:
        store.meta["late"] = "written"
        assert read(session)["late"] == "written"
        assert read(session, keys=("late",)) == {"late": "written"}
    assert_idle(session)


@every_reader
def test_only_the_chosen_keys_are_read(session, read):
    damage(session, "meta", "nested")
    keys = ("format_version", "none", "missing", "format_version")
    assert read(session, keys=keys) == {"format_version": FORMAT_VERSION, "none": None}
    assert_idle(session)


@lenient_reader
def test_a_damaged_value_leaves_the_others_readable(session, read):
    whole = read(session)
    damage(session, "meta", "nested")
    assert read(session, keys=("nested", "session_id")) == {"session_id": "sess"}
    assert read(session) == {k: v for k, v in whole.items() if k != "nested"}
    assert_idle(session)


def test_a_strict_read_refuses_a_damaged_value_it_was_asked_for(session):
    damage(session, "meta", "nested")
    with pytest.raises(MetaDecodeError):
        read_strict_session_meta(session, keys=("nested",))
    assert_idle(session)


@pytest.mark.parametrize("version", [2, 3, 4])
def test_a_damaged_format_marker_is_made_up_for_by_the_tables(tmp_path, version):
    """Taken for v1, such a file would go through the wrong conversion."""
    path = tmp_path / "session.kohakutr"
    store = SessionStore(path)
    store.meta["format_version"] = version
    store.append_event(
        "alice", "text", {"content": "x"}, turn_index=2, parent_branch_path=[(1, 1)]
    )
    store.save_conversation("alice", [{"role": "user", "content": "x"}])
    store.close(update_status=False)
    assert detect_format_version(path) == version
    with closing(sqlite3.connect(path)) as db:
        db.execute(
            "UPDATE meta SET value = substr(value, 1, 9) WHERE key = ?",
            (b"format_version",),
        )
        db.commit()
    assert detect_format_version(path) == version


@every_reader
@pytest.mark.parametrize("keys", ["format_version", ["format_version"], ("ok", 1), 3])
def test_keys_that_are_no_tuple_of_names_are_refused(tmp_path, read, keys):
    with pytest.raises(TypeError):
        read(tmp_path / "missing.kohakutr", keys=keys)


@every_reader
def test_a_missing_file_is_not_created(tmp_path, read):
    path = tmp_path / "missing.kohakutr"
    with pytest.raises(FileNotFoundError):
        read(path)
    assert not path.exists()
    assert not GATE.snapshot(path).registered


@pytest.mark.parametrize("table", ["", "CREATE TABLE other(x)"], ids=["empty", "other"])
@pytest.mark.parametrize("keys", [None, ()], ids=["all", "no-key"])
def test_a_file_without_metadata_is_empty_or_no_session(tmp_path, table, keys):
    path = tmp_path / "unrelated.sqlite"
    with closing(sqlite3.connect(path)) as db:
        db.execute(table)
        db.commit()
    assert read_session_meta(path, keys=keys) == {}
    with pytest.raises(MetadataReadError) as refused:
        _alone(path, keys=keys)
    assert (refused.value.stage, refused.value.cleanup_errors) == ("sql", ())
    with pytest.raises(KohakuVaultError, match="no such table: meta"):
        read_strict_session_meta(path, keys=keys)
    assert_idle(path)


@pytest.mark.parametrize("strict", [False, True])
def test_a_file_that_may_still_be_open_is_known_as_such(session, monkeypatch, strict):
    failure, dispose = RuntimeError("close failed"), metadata_mod.dispose

    def close_then_fail(handle):
        dispose(handle)
        raise failure

    monkeypatch.setattr(metadata_mod, "dispose", close_then_fail)
    if strict:
        with pytest.raises(ResourceReleaseError) as caught:
            read_strict_session_meta(session, keys=())
        assert caught.value.__cause__ is failure
    else:
        assert read_session_meta(session)["session_id"] == "sess"
    assert GATE.snapshot(session).legacy_uncertain
