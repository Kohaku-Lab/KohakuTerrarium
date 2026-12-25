"""A resume that writes a new file says so before it starts."""

from pathlib import Path

import pytest

from kohakuterrarium.session.resume.announce import announce_migration_if_needed
from tests.helpers.sessions.session_formats import store_whole


@pytest.mark.parametrize("old", [False, True])
def test_only_a_file_of_an_older_format_is_announced(store, capsys, old):
    store.init_meta("s", "agent", "", "", ["alice"])
    store.close()
    if old:
        store_whole(store.path)
    announce_migration_if_needed(Path(store.path))
    announced = capsys.readouterr().out
    assert ("s.kohakutr -> s.kohakutr-v4" in announced) is old
    announce_migration_if_needed(Path(f"{store.path}-missing"))
    assert capsys.readouterr().out == ""
