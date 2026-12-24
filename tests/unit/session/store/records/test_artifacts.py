"""Unit tests for :mod:`kohakuterrarium.session.store.records.artifacts`."""

from pathlib import Path

import pytest

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.session.store.records.artifacts import (
    artifact_target,
    artifacts_dir_for,
    carried_name,
    resolve_artifact_file,
    resolve_artifact_relpath,
    write_artifact_bytes,
)

# ── resolve_artifact_relpath ────────────────────────────────────


class TestResolveArtifactRelpath:
    def test_valid_relative(self):
        assert resolve_artifact_relpath("a.png") == Path("a.png")
        assert resolve_artifact_relpath("sub/a.png") == Path("sub/a.png")

    def test_empty_rejected(self):
        with pytest.raises(ValueError, match="non-empty"):
            resolve_artifact_relpath("")

    def test_absolute_rejected(self, tmp_path):
        # Use a platform-correct absolute path (tmp_path is absolute).
        absolute = str(tmp_path / "abs.png")
        with pytest.raises(ValueError, match="relative"):
            resolve_artifact_relpath(absolute)

    def test_traversal_rejected(self):
        with pytest.raises(ValueError, match="traversal"):
            resolve_artifact_relpath("../escape.png")
        with pytest.raises(ValueError, match="traversal"):
            resolve_artifact_relpath("a/../b.png")


# ── artifacts_dir_for ───────────────────────────────────────────


class TestArtifactsDirFor:
    def test_creates_sibling_dir(self, tmp_path):
        session = tmp_path / "my-session.kohakutr.v2"
        session.write_text("")
        out = artifacts_dir_for(session)
        # Sibling named <stem>.artifacts/.
        assert out.parent == tmp_path
        assert out.name == "my-session.kohakutr.artifacts"
        assert out.is_dir()


# ── write_artifact_bytes ────────────────────────────────────────


class TestWriteArtifactBytes:
    def test_writes_bytes(self, tmp_path):
        d = tmp_path / "art"
        d.mkdir()
        out = write_artifact_bytes(d, "x.png", b"PNG-RAW")
        assert out.read_bytes() == b"PNG-RAW"

    def test_subdir_created(self, tmp_path):
        d = tmp_path / "art"
        d.mkdir()
        out = write_artifact_bytes(d, "sub/a.png", b"data")
        assert out.parent.is_dir()
        assert out.read_bytes() == b"data"

    def test_rejects_traversal(self, tmp_path):
        d = tmp_path / "art"
        d.mkdir()
        with pytest.raises(ValueError):
            write_artifact_bytes(d, "../escape.png", b"x")

    def test_symlink_escape_rejected(self, tmp_path, monkeypatch):
        """A relpath that resolves outside the artifacts dir (via a
        compromised parent directory or pre-existing symlink) is
        rejected after final resolution."""
        d = tmp_path / "art"
        d.mkdir()

        # Force Path.resolve() to return an outside path to simulate
        # a symlink escape.
        original_resolve = Path.resolve

        def fake_resolve(self):
            if str(self).endswith(".png"):
                return Path("/some/other/place.png")
            return original_resolve(self)

        monkeypatch.setattr(Path, "resolve", fake_resolve)
        with pytest.raises(ValueError, match="escapes"):
            write_artifact_bytes(d, "x.png", b"data")


def test_a_file_that_appears_while_it_is_looked_up_is_found(tmp_path, monkeypatch):
    folder = tmp_path / "s.artifacts"
    (folder / "sub").mkdir(parents=True)
    (folder / "sub" / "a.png").write_bytes(b"x")
    resolve = Path.resolve

    def with_prefix(self, *args):
        found = resolve(self, *args)
        return Path(f"\\\\?\\{found}") if found.name == "a.png" else found

    with monkeypatch.context() as scoped:
        scoped.setattr(Path, "resolve", with_prefix)
        assert resolve_artifact_file(folder, "sub/a.png").read_bytes() == b"x"
        assert artifact_target(folder, "sub/a.png") == folder / "sub" / "a.png"
    with pytest.raises(InvalidRequestError):
        resolve_artifact_file(folder, "../other")


def test_files_from_other_places_never_share_a_name():
    paths = ["C:/a/pic.png", "C:/b/pic.png", "/a/pic.png", "C:\\a\\pic.png"]
    names = {carried_name(path) for path in paths}
    assert len(names) == len(paths)
    assert all(name.startswith("carried/") for name in names)
    assert all(name.endswith("/pic.png") for name in names)
    assert carried_name("/x/a b:?*.png").rsplit("/", 1)[1] == "a_b___.png"


def test_an_upgraded_session_finds_the_files_of_its_older_file(tmp_path):
    folder = artifacts_dir_for(tmp_path / "s.kohakutr.v3")
    assert folder.name == "s.kohakutr.artifacts"
    older = tmp_path / "s.artifacts"
    write_artifact_bytes(older, "apps/page.html", b"old")
    write_artifact_bytes(older, "both.txt", b"old")
    write_artifact_bytes(folder, "both.txt", b"new")
    assert resolve_artifact_file(folder, "apps/page.html").read_bytes() == b"old"
    assert resolve_artifact_file(folder, "both.txt").read_bytes() == b"new"
    # The older file knows nothing of the newer one, and other names stay apart.
    write_artifact_bytes(folder, "later.txt", b"new")
    for other, name in ((older, "later.txt"), (tmp_path / "t.artifacts", "both.txt")):
        with pytest.raises(NotFoundError):
            resolve_artifact_file(other, name)


def test_the_older_folder_must_be_a_real_neighbour(tmp_path):
    (tmp_path / "in").mkdir()
    folder = artifacts_dir_for(tmp_path / "in" / "s.kohakutr.v3")
    write_artifact_bytes(tmp_path / "outside", "secret.txt", b"x")
    try:
        (tmp_path / "in" / "s.artifacts").symlink_to(
            tmp_path / "outside", target_is_directory=True
        )
    except OSError:
        pytest.skip("no right to make links here")
    with pytest.raises(NotFoundError):
        resolve_artifact_file(folder, "secret.txt")
