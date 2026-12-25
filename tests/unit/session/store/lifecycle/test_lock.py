"""Writer-lock contention names the process that actually holds the lock."""

import os

import pytest

from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.session.open_words import OPEN, in_all_languages
from kohakuterrarium.session.store.lifecycle.lock import (
    acquire_writer_lock,
    release_writer_lock,
)
from kohakuterrarium.utils.process_name import APP
from kohakuterrarium.utils.sentences import LANGUAGES


def test_same_process_holder_is_reported_as_this_process(tmp_path):
    target = str(tmp_path / "session.kohakutr")
    held = acquire_writer_lock(target)
    try:
        with pytest.raises(SessionLockedError) as excinfo:
            acquire_writer_lock(target)
    finally:
        release_writer_lock(held)

    message = str(excinfo.value)
    assert "open in this process" in message
    assert "another process" not in message
    assert excinfo.value.holder_pid == os.getpid()


@pytest.mark.parametrize(
    "named", [APP, "", "`kt setup`", "the KohakuTerrarium server on port 8001"]
)
def test_the_page_says_in_its_own_language_where_a_session_is_open(named):
    """Every name a process gives itself is known to the translations."""
    refusal = OPEN.format(
        name=named or "another process", pid=7, path="C:/x (1)/a.kohakutr"
    )
    said = in_all_languages(refusal)
    assert set(said) == set(LANGUAGES)
    for text in said.values():
        assert "7" in text and "{" not in text
        assert "the Kohaku" not in text and "another process" not in text
        assert ("8001" in text) is ("8001" in named)
        assert ("`kt setup`" in text) is ("setup" in named)


def test_lock_is_reacquirable_after_release(tmp_path):
    target = str(tmp_path / "session.kohakutr")
    first = acquire_writer_lock(target)
    release_writer_lock(first)

    again = acquire_writer_lock(target)
    try:
        assert again.held
    finally:
        release_writer_lock(again)
