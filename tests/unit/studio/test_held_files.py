"""A file somebody reads at that moment is written all the same, and one that cannot be
read then is not written over."""

import asyncio
import os
from pathlib import Path

import pytest

from kohakuterrarium.api.routes.catalog import packages
from kohakuterrarium.computer.desks import note_used
from kohakuterrarium.computer.settings import save_settings, settings_path
from kohakuterrarium.packages.locations import packages_dir
from kohakuterrarium.studio.chat.record import ChatRecord, Link
from kohakuterrarium.studio.editors import skills_state
from kohakuterrarium.studio.editors.creatures_crud import save_creature
from kohakuterrarium.studio.editors.yaml.creature import save_creature_file
from kohakuterrarium.studio.editors.yaml.manifest import save_manifest
from kohakuterrarium.studio.gems.record.results import Results
from kohakuterrarium.studio.gems.record.settings import GemSettings
from kohakuterrarium.studio.identity import session_summary
from kohakuterrarium.studio.identity.ui_extensions import (
    set_enabled,
    ui_extensions_path,
)
from kohakuterrarium.studio.manage.record.work import WorkList
from kohakuterrarium.studio.persistence.projects.store import (
    projects_path,
    update_document,
)
from kohakuterrarium.utils.config_dir import config_path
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


def _skills(tmp_path, word):
    skills_state.set_enabled(word, True)
    return config_path() / "skill_state.json"


def _computer(tmp_path, word):
    save_settings({"places": [word]})
    return settings_path()


def _summaries(tmp_path, word):
    session_summary.save_settings({"model": word})
    return session_summary.settings_path()


def _used_places(tmp_path, word):
    note_used(word)
    return config_path() / "computer" / "used.json"


def _work(tmp_path, word):
    WorkList(tmp_path / "work.json").add(word, now=1, by="user")
    return tmp_path / "work.json"


def _results(tmp_path, word):
    settings = GemSettings(timezone="UTC")
    Results(tmp_path / "results.json").add(word, now=1, settings=settings)
    return tmp_path / "results.json"


def _bots(tmp_path, word):
    record = ChatRecord.load(tmp_path / "door.json")
    record.links.append(Link(word, "discord"))
    record.save()
    return tmp_path / "door.json"


# Elsewhere a file that is read can be replaced, and a refusal does not pass.
@pytest.mark.skipif(os.name != "nt", reason="only Windows holds a file that is read")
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


@pytest.mark.parametrize(
    "write",
    [_extensions, _skills, _summaries, _computer, _used_places, _work, _results, _bots],
)
def test_what_cannot_be_read_is_not_written_over(tmp_path, monkeypatch, write):
    path = write(tmp_path, "before")
    saved, read = path.read_bytes(), Path.open

    def held(self, *args, **kwargs):
        if self == path:
            raise PermissionError(13, "in use", str(self))
        return read(self, *args, **kwargs)

    with monkeypatch.context() as while_held:
        while_held.setattr(Path, "open", held)
        while_held.setattr(atomic.time, "sleep", lambda _seconds: None)
        with pytest.raises(PermissionError):
            write(tmp_path, "after")
    assert path.read_bytes() == saved
    write(tmp_path, "after")
    assert "after" in path.read_text("utf-8")
