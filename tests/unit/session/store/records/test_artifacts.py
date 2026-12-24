"""Where the files of a session lie, and that no name leads anywhere else."""

from pathlib import Path

import pytest

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.session.store.records.artifacts import (
    artifact_target,
    artifacts_dir_for,
    carried_name,
    resolve_artifact_file,
    write_artifact_bytes,
)


def test_a_file_is_written_below_the_folder_of_its_session(tmp_path):
    folder = artifacts_dir_for(tmp_path / "my-session.kohakutr.v2")
    assert folder == tmp_path / "my-session.kohakutr.artifacts"
    assert folder.is_dir()
    for name in ("x.png", "sub/a.png"):
        assert write_artifact_bytes(folder, name, b"data") == folder / name
        assert (folder / name).read_bytes() == b"data"


@pytest.mark.parametrize("name", ["", "../escape.png", "a/../b.png", "absolute"])
def test_no_name_leads_out_of_the_folder(tmp_path, name):
    folder = tmp_path / "art"
    folder.mkdir()
    if name == "absolute":
        name = str(tmp_path / "abs.png")
    with pytest.raises(ValueError):
        write_artifact_bytes(folder, name, b"x")
    with pytest.raises(InvalidRequestError):
        resolve_artifact_file(folder, name)
    assert [*tmp_path.rglob("*.png")] == []


def test_a_name_that_resolves_to_another_place_is_refused(tmp_path, monkeypatch):
    folder = tmp_path / "art"
    folder.mkdir()
    resolve = Path.resolve

    def like_a_link(self, *args):
        if self.name == "x.png":
            return resolve(tmp_path / "outside.png")
        return resolve(self, *args)

    monkeypatch.setattr(Path, "resolve", like_a_link)
    with pytest.raises(ValueError, match="escapes"):
        write_artifact_bytes(folder, "x.png", b"data")
    with pytest.raises(InvalidRequestError, match="escapes"):
        resolve_artifact_file(folder, "x.png")
    assert not (folder / "x.png").exists()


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
