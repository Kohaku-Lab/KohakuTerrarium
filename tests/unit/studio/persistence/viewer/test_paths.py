"""Which file a session name means."""

import os
from functools import partial

import pytest

from kohakuterrarium.studio.persistence.viewer import paths as p


@pytest.mark.parametrize("sep", ["/"] + (["\\"] if os.name == "nt" else []))
def test_a_name_with_a_folder_part_names_no_session(tmp_path, sep):
    mine, theirs = tmp_path / "mine", tmp_path / "theirs"
    for folder in (mine, theirs):
        folder.mkdir()
        (folder / "s.kohakutr").touch()
        (folder / "t.kohakutr.v2").touch()
    assert p.resolve_session_path("s", mine) == mine / "s.kohakutr"
    for name in ("s", "t"):
        for asked in (f"..{sep}theirs{sep}{name}", str(theirs / name)):
            assert p.resolve_session_path(asked, mine) is None, asked


class TestIsSessionFileName:
    @pytest.mark.parametrize(
        "name", ["a.kohakutr", "b.kohakutr.v2", "c.kt", ".hidden.kohakutr"]
    )
    def test_accepts_every_form(self, name):
        assert p.is_session_file_name(name)

    @pytest.mark.parametrize(
        "name",
        [
            "a.txt",
            "a.kohakutr-wal",
            "a.kohakutr-shm",
            "a.artifacts",
            "kohakutr",
            "a.kohakutr.v3-wal",
            "a.kohakutr.v3.lock",
            "a.kohakutr.v3.drives",
            "a.kohakutr.v3.drives.migrate-lock",
            "a.kohakutr.v",
            "a.kohakutr.vnext",
        ],
    )
    def test_rejects_sidecars_and_unrelated_names(self, name):
        assert not p.is_session_file_name(name)


class TestAllSessionFiles:

    def test_includes_mirror_directory(self, tmp_path):
        (tmp_path / "a.kohakutr").write_bytes(b"x")
        mirror = tmp_path / "mirror"
        mirror.mkdir()
        (mirror / "worker.kohakutr").write_bytes(b"x")
        (mirror / "notes.txt").write_bytes(b"x")
        names = {f.name for f in p.all_session_files(tmp_path)}
        assert names == {"a.kohakutr", "worker.kohakutr"}

    def test_the_scan_tells_size_time_and_use_of_each_file(self, tmp_path):
        (tmp_path / "a.kohakutr").write_bytes(b"xyz")
        (tmp_path / "b.kohakutr").write_bytes(b"x")
        (tmp_path / "b.kohakutr-wal").write_bytes(b"x")
        found = {f.path.name: f for f in p.scan_session_files(tmp_path)}
        assert found.keys() == {"a.kohakutr", "b.kohakutr"}
        alone = found["a.kohakutr"]
        assert (alone.stat.st_size, alone.in_use) == (3, False)
        assert alone.stat.st_mtime == alone.path.stat().st_mtime
        assert found["b.kohakutr"].in_use is True


class TestResolveSessionPath:

    @pytest.mark.parametrize(
        "files, found",
        [
            (["alice.kohakutr", "alice.kohakutr.v2", "alice.kohakutr.v3"], -1),
            (["alice.kt", "alice.kt-v4"], -1),
            # A part of the name, when only one session has it.
            (["my-alice-run.kohakutr"], 0),
            (["alice-one.kohakutr", "alice-two.kohakutr"], None),
        ],
    )
    def test_the_newest_file_of_the_one_session_meant(self, tmp_path, files, found):
        for name in files:
            (tmp_path / name).write_bytes(b"x")
        wanted = None if found is None else tmp_path / files[found]
        assert p.resolve_session_path("alice", tmp_path) == wanted

    def test_a_name_is_no_pattern(self, tmp_path):
        """Deleting the session ``*`` would delete any one of them."""
        for name in ("alice.kohakutr.v2", "bob.kohakutr.v3"):
            (tmp_path / name).write_bytes(b"x")
        for name in ("*", "?lice", "[ab]*"):
            assert p.resolve_session_path(name, tmp_path) is None, name

    def test_exact_lookup_takes_no_part_of_a_name(self, tmp_path):
        path = tmp_path / "alice-in-wonderland.kohakutr"
        path.write_bytes(b"x")
        find = partial(p.resolve_session_path, session_dir=tmp_path, partial=False)
        assert find("wonderland") is None
        assert find("alice-in-wonderland") == path

    def test_multiple_stem_matches_prefer_highest_version(self, tmp_path):
        # Mirrored files miss the exact-name lookups in the main directory,
        # so the stem-match branch has to choose between them.
        mirror = tmp_path / "mirror"
        mirror.mkdir()
        for suffix in ("", ".v2", ".v10", ".v3"):
            (mirror / f"alice.kohakutr{suffix}").write_bytes(b"x")
        resolved = p.resolve_session_path("alice", tmp_path)
        assert resolved == mirror / "alice.kohakutr.v10"


class TestAllVersionsForSession:

    def test_companions_of_a_versioned_file_are_not_versions(self, tmp_path):
        for suffix in ("", ".lock", ".drives", ".drives.migrate-lock", "-wal"):
            (tmp_path / f"alice.kohakutr.v3{suffix}").write_bytes(b"x")
        versions = [f.name for f in p.all_versions_for_session("alice", tmp_path)]
        assert versions == ["alice.kohakutr.v3"]


class TestPickCanonicalPerSession:
    def test_one_path_per_logical_session_highest_version(self, tmp_path):
        (tmp_path / "alice.kohakutr").write_bytes(b"x")
        (tmp_path / "alice.kohakutr.v2").write_bytes(b"x")
        (tmp_path / "bob.kohakutr").write_bytes(b"x")
        canonical = {f.name for f in p.pick_canonical_per_session(tmp_path)}
        # alice collapses to its v2; bob stands alone.
        assert canonical == {"alice.kohakutr.v2", "bob.kohakutr"}
