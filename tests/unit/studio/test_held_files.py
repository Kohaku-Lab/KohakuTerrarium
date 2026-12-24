"""A file somebody reads at that moment is written all the same."""

import asyncio
import os

import pytest

from kohakuterrarium.api.routes.catalog import packages
from kohakuterrarium.computer.settings import save_settings, settings_path
from kohakuterrarium.packages.locations import packages_dir
from kohakuterrarium.studio.editors.creatures_crud import save_creature
from kohakuterrarium.studio.editors.yaml.creature import save_creature_file
from kohakuterrarium.studio.editors.yaml.manifest import save_manifest
from kohakuterrarium.studio.identity.ui_extensions import (
    set_enabled,
    ui_extensions_path,
)
from kohakuterrarium.studio.persistence.projects.store import (
    projects_path,
    update_document,
)
from kohakuterrarium.utils.file import atomic


def _creature(tmp_path, word):
    save_creature(tmp_path, "helper", {"config": {"description": word}})
    return tmp_path / "helper" / "config.yaml"


def _wiring(tmp_path, word):
    save_creature_file(tmp_path / "config.yaml", {"description": word})
    return tmp_path / "config.yaml"


def _manifest(tmp_path, word):
    save_manifest(tmp_path / "kohaku.yaml", {"name": word})
    return tmp_path / "kohaku.yaml"


def _package_file(tmp_path, word):
    folder = packages_dir() / "crew"
    folder.mkdir(parents=True, exist_ok=True)
    body = packages.FileWrite(content=word)
    asyncio.run(packages.write_package_file("crew", "notes.md", body))
    return folder / "notes.md"


def _projects(tmp_path, word):
    update_document(lambda document: document.update(note=word))
    return projects_path()


def _extensions(tmp_path, word):
    set_enabled(word, True)
    return ui_extensions_path()


def _computer(tmp_path, word):
    save_settings({"places": [word]})
    return settings_path()


@pytest.mark.parametrize(
    "write",
    [
        _creature,
        _wiring,
        _manifest,
        _package_file,
        _projects,
        _extensions,
        _computer,
    ],
)
def test_a_reader_does_not_cost_the_save(tmp_path, monkeypatch, write):
    path = write(tmp_path, "before")
    reader, replace = path.open("rb"), os.replace

    def as_on_windows(source, target):
        if not reader.closed:
            raise PermissionError(13, "in use", str(source), None, str(target))
        replace(source, target)

    monkeypatch.setattr(os, "replace", as_on_windows)
    # The reader is done while the writer waits.
    monkeypatch.setattr(atomic.time, "sleep", lambda _: reader.close())
    write(tmp_path, "after")
    assert reader.closed
    assert "after" in path.read_text("utf-8")
    assert [p.name for p in path.parent.iterdir() if "tmp" in p.name] == []
