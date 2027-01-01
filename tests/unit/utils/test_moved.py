"""Where a saved path is after KT went to another computer, also to another system."""

import os
from pathlib import Path, PureWindowsPath

import pytest

from kohakuterrarium.cli.identity.moved import moved_cli
from kohakuterrarium.utils import moved
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.project_key import project_key

ALICE = "C:\\Users\\alice"
ANN = "/home/ann"


@pytest.fixture
def me(tmp_path, monkeypatch) -> Path:
    """The home folder of a user whose KT was on Windows, then on Linux, and is here."""
    home = tmp_path / "me"
    for folder in (".kohakuterrarium/sessions", "code/shop"):
        (home / folder).mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("KT_CONFIG_DIR", str(home / ".kohakuterrarium"))
    monkeypatch.delenv("KT_SESSION_DIR", raising=False)
    moved.note_place(
        moved.Place(
            f"{ALICE}\\.kohakuterrarium", ALICE, f"{ALICE}\\.kohakuterrarium\\sessions"
        ),
        moved.Place(f"{ANN}/.kohakuterrarium", ANN, f"{ANN}/.kohakuterrarium/sessions"),
    )
    return home


@pytest.mark.parametrize(
    ("saved", "now"),
    [
        (f"{ALICE}\\code\\shop", "code/shop"),
        # Windows writes a path in more than one way.
        ("c:/users/ALICE/code/shop", "code/shop"),
        (f"{ANN}/code/shop", "code/shop"),
        # KT's own folder came along whole, whether or not this is there already.
        (
            f"{ALICE}\\.kohakuterrarium\\work\\new",
            ".kohakuterrarium/work/new",
        ),
        # In neither home folder: where it has to be put.
        (f"{ALICE}\\code\\gone", "code/gone"),
        # Somebody else's, or outside: nothing is made up.
        ("C:\\Users\\alice2\\code\\shop", None),
        (f"{ALICE}\\..\\alice\\code\\shop", None),
        ("/home/Ann/code/shop", None),
        ("code/shop", None),
        ("", None),
        ("/help me", None),
    ],
)
def test_a_saved_path_is_found_here(me, saved, now):
    assert moved.now_at(saved) == (saved if now is None else str(me / now))


def test_paths_inside_a_record_are_followed(me):
    record = {f"{ALICE}\\code\\shop": [("see C:\\Users\\alice", f"{ANN}/code/shop")]}
    shop = str(me / "code" / "shop")
    assert moved.follow(record) == {shop: [("see C:\\Users\\alice", shop)]}


def test_a_told_folder_is_found_by_each_of_its_names(me, tmp_path):
    far, farther = tmp_path / "far", tmp_path / "farther"
    (far / "notes").mkdir(parents=True)
    (farther / "notes").mkdir(parents=True)
    names = [f"{ALICE}\\notes", f"{ANN}/notes", str(me / "notes")]
    # Told by the name of one place, saved under that of another.
    moved.tell_moved(names[0], str(far / "notes"))
    assert {moved.now_at(name) for name in names} == {str(far / "notes")}

    (far / "notes").rmdir()
    moved.tell_moved(str(far), str(farther))
    assert {moved.now_at(name) for name in names} == {str(farther / "notes")}

    # A folder that is there again is the one that is meant.
    (me / "notes").mkdir()
    assert moved.now_at(str(me / "notes")) == str(me / "notes")


def test_a_project_keeps_its_key_wherever_kt_goes(me, tmp_path):
    shop = me / "code" / "shop"
    key = project_key(shop)
    first = moved.first_at(os.path.realpath(shop))
    assert first == PureWindowsPath(ALICE, "code", "shop")

    far = tmp_path / "far"
    shop.rename(far)
    assert project_key(far) != key
    moved.tell_moved(str(shop), str(far))
    assert project_key(far) == key


@pytest.mark.parametrize("around_last", [False, True])
def test_a_moved_project_keeps_its_key_when_the_folder_around_it_moved_too(
    me, tmp_path, around_last
):
    shop, far = me / "code" / "shop", tmp_path / "far"
    key = project_key(shop)
    far.mkdir()
    shop.rename(far / "store")
    shop.parent.rmdir()
    moves = [(str(shop), str(far / "store")), (str(shop.parent), str(far))]
    for old, new in moves if around_last else reversed(moves):
        moved.tell_moved(old, new)
    assert project_key(far / "store") == key


def test_nothing_is_followed_or_written_before_kt_has_a_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "none"))
    moved.note_place()
    assert not config_path().exists() and not moved.has_moved()


@pytest.mark.parametrize("old", [f"{ALICE}\\gone", "/srv/gone"])
def test_a_told_folder_is_forgotten_although_it_is_not_there(me, tmp_path, old):
    assert moved_cli(old, str(tmp_path / "nowhere")) == 1
    assert moved_cli(old, str(tmp_path)) == 0
    assert moved.now_at(old) == str(tmp_path)
    assert moved_cli(old, old) == 0
    assert moved.told() == {}
