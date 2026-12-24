"""Which folder an address of the file service means, and that nothing leaves it."""

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.laboratory.adapters.file_scopes import (
    ScopeError,
    _ensure_in_root,
    resolve_in_scope,
    resolve_scope_root,
)


class _Engine:
    """An engine with one creature, made of what the scopes read of it."""

    def __init__(self, executor=None, config=None):
        agent = SimpleNamespace(executor=executor, config=config)
        self._creature = SimpleNamespace(agent=agent)

    def get_creature(self, creature_id):
        if creature_id != "cid":
            raise KeyError(creature_id)
        return self._creature


def _working_in(folder):
    return SimpleNamespace(_working_dir=folder)


@pytest.fixture
def settings(tmp_path, monkeypatch):
    folder = tmp_path / "settings"
    monkeypatch.setenv("KT_CONFIG_DIR", str(folder))
    (folder / "packages" / "mypkg").mkdir(parents=True)
    return folder


def test_each_address_means_its_folder(settings, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    engine = _Engine(_working_in(work))
    for address, folder in (
        ("config://", settings),
        ("package://mypkg", settings / "packages" / "mypkg"),
        ("workspace://cid", work),
        ("workspace://cid/", work),
        ("memory://cid", work / "memory"),
    ):
        assert Path(resolve_scope_root(address, engine)) == folder
    recipe = resolve_scope_root("recipe://r1", engine)
    assert recipe.name == "r1" and recipe.is_dir()


def test_a_creature_without_a_working_folder_uses_that_of_its_config(tmp_path):
    here = str(tmp_path)
    for engine in (
        _Engine(_working_in(""), SimpleNamespace(pwd=here)),
        _Engine(None, SimpleNamespace(pwd=None, agent_path=here)),
    ):
        assert Path(resolve_scope_root("workspace://cid", engine)) == tmp_path


@pytest.mark.parametrize(
    "address",
    [
        "noseparator",
        "://cid",
        "bogus://x",
        "config://something",
        "recipe://",
        "package://",
        "package://missing-pkg",
        "workspace://",
        "workspace://cid",
        "memory://",
        "memory://cid",
    ],
)
def test_an_address_that_means_no_folder_is_refused(settings, address):
    with pytest.raises(ScopeError):
        resolve_scope_root(address, _Engine())


def test_a_path_stays_in_its_folder(settings, tmp_path):
    engine = _Engine()
    root = resolve_scope_root("recipe://r1", engine)
    assert resolve_in_scope("recipe://r1", "", engine) == root.resolve()
    inside = resolve_in_scope("recipe://r1", "sub/file.txt", engine)
    assert inside == (root / "sub" / "file.txt").resolve()
    for outside in ("../escape.txt", "sub/../../escape", str(tmp_path / "a.txt")):
        with pytest.raises(ScopeError):
            resolve_in_scope("recipe://r1", outside, engine)


@pytest.mark.skipif(os.name != "nt", reason="the prefix belongs to Windows")
def test_a_folder_that_appears_during_the_check_is_inside(tmp_path, monkeypatch):
    resolve = Path.resolve

    def with_prefix(self, *args):
        found = resolve(self, *args)
        return Path(f"\\\\?\\{found}") if found.name == "a.png" else found

    monkeypatch.setattr(Path, "resolve", with_prefix)
    assert _ensure_in_root(tmp_path, "new/a.png") == (tmp_path / "new" / "a.png")
