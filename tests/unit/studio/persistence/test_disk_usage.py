"""What saved sessions take on the disk, file by file."""

import pytest

from kohakuterrarium.studio.persistence.store import disk_usage


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("a.kohakutr-v4", "session"),
        ("a.kohakutr-v4-wal", "session"),
        ("a.kohakutr-v4.drives", "session"),
        ("a.kohakutr-v4.drives.migration.lock", "session"),
        ("mirror/b.kohakutr", "session"),
        ("a.kohakutr.v3", "old"),
        ("a.kohakutr.v3.drives", "old"),
        ("a.kohakutr", "old"),
        ("a.artifacts/generated_images/one.png", "artifacts"),
        ("deleted.artifacts/one.png", "artifacts"),
        (".kt-search/a.kohakutr.search", "search"),
        (".kt-index.kvault-wal", "search"),
        (".kt-index.26.kvault", "search"),
        ("notes.txt", None),
    ],
)
def test_each_file_counts_once_as_what_it_is(tmp_path, name, kind):
    for session in ("a.kohakutr", "a.kohakutr.v3", "a.kohakutr-v4"):
        (tmp_path / session).write_bytes(b"x" * 100)
    before = disk_usage(tmp_path)
    file = tmp_path / name
    file.parent.mkdir(parents=True, exist_ok=True)
    added = 1000 - (file.stat().st_size if file.exists() else 0)
    file.write_bytes(b"x" * 1000)
    after = disk_usage(tmp_path)
    kinds = ("session", "old", "search", "artifacts")
    grown = {k: after[f"{k}_bytes"] - before[f"{k}_bytes"] for k in kinds}
    assert grown == {k: added if k == kind else 0 for k in kinds}
    assert after["total_bytes"] == sum(after[f"{k}_bytes"] for k in kinds)
