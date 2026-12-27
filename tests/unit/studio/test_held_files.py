"""A file somebody reads at that moment is written all the same, one that cannot be read
then is not written over, and what a broken one holds is kept."""

import asyncio
import json
import os
from dataclasses import replace
from pathlib import Path

import pytest

from kohakuterrarium.api.auth.config_write import config_toml_path, write_auth_section
from kohakuterrarium.api.routes.catalog import packages
from kohakuterrarium.computer.desks import note_used
from kohakuterrarium.computer import settings as computer
from kohakuterrarium.computer.settings import save_settings, settings_path
from kohakuterrarium.packages.locations import packages_dir
from kohakuterrarium.studio.audit.machine import machine_findings
from kohakuterrarium.studio.chat.record import ChatRecord, Link
from kohakuterrarium.studio.editors import skills_state
from kohakuterrarium.studio.editors.creatures_crud import save_creature
from kohakuterrarium.studio.editors.yaml.creature import save_creature_file
from kohakuterrarium.studio.editors.yaml.manifest import save_manifest
from kohakuterrarium.studio.gems.record.results import Results
from kohakuterrarium.studio.gems.record.settings import GemSettings
from kohakuterrarium.studio.identity import node_settings, session_summary
from kohakuterrarium.studio.identity.drive_settings import settings as drives
from kohakuterrarium.studio.identity.ui_extensions import (
    set_enabled,
    ui_extensions_path,
)
from kohakuterrarium.studio.manage.record.work import WorkList
from kohakuterrarium.studio.persistence.projects.store import (
    projects_path,
    update_document,
)
from kohakuterrarium.terminal.ktui.settings.remembered import KtuiConfig
from kohakuterrarium.terrarium.attention import settings as attention
from kohakuterrarium.terrarium.spawn import settings as spawn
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


def _spawn(tmp_path, word):
    spawn.save_settings({"first": len(word)})
    return spawn.settings_path()


def _attention(tmp_path, word):
    attention.save_settings({})
    return attention.settings_path()


def _login(tmp_path, word):
    write_auth_section({"host_token": word})
    return config_toml_path()


def _ktui(tmp_path, word):
    config = KtuiConfig.load()
    config.panes = {word: {"width": 30, "collapsed": False}}
    config.save()
    return config_path() / "ktui.json"


def _drives(tmp_path, word):
    drives.save_settings(drives.default_settings())
    return drives.drive_settings_path()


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
    [
        _extensions,
        _skills,
        _summaries,
        _computer,
        _used_places,
        _login,
        _work,
        _results,
        _bots,
    ],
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


@pytest.mark.parametrize(
    "write",
    [
        _extensions,
        _skills,
        _summaries,
        _computer,
        _used_places,
        _spawn,
        _attention,
        _login,
        _ktui,
        _drives,
        _work,
        _results,
        _bots,
    ],
)
def test_what_a_broken_file_holds_is_kept_once(tmp_path, write):
    path = write(tmp_path, "before")
    by_hand = b'{"chosen": "by hand",, [\n'

    def kept():
        beside = path.parent.glob(f"{path.name}?*")
        return [one for one in beside if one.read_bytes() == by_hand]

    path.write_bytes(by_hand)
    if os.name == "posix":
        path.chmod(0o600)
    write(tmp_path, "after")
    assert path.read_bytes() != by_hand
    write(tmp_path, "again")
    [aside] = kept()
    path.write_bytes(by_hand)
    write(tmp_path, "after")
    assert kept() == [aside]
    if os.name == "posix":
        assert aside.stat().st_mode & 0o777 == 0o600

    told = {f.id: f.items for f in machine_findings()}.get("settings.damaged", ())
    in_settings = config_path() in path.parents
    assert [item["label"] for item in told] == [str(aside)] * in_settings


# What is on by default counts as off with any value but true.
OFF = {"network": "no", "project_folder": 0}


@pytest.mark.parametrize(
    ("settings", "good", "bad", "change"),
    [
        (computer, {"places": ["linux"]}, {"browser": "yes"}, {"network": False}),
        (computer, {"places": ["linux"]}, OFF, {"browser": True}),
        (computer, {"network": False}, {"places": "linux"}, {"browser": True}),
        (node_settings, {"idle_minutes": 3}, {"process": "alone"}, {}),
        (spawn, {"first": 5}, {"ratio": 7}, {}),
        (attention, {"messages": 4}, {"mode": "never", "typo": 1}, {}),
        (
            session_summary,
            {"source": "heuristic"},
            {"every_n_turns": 0},
            {"model": "a"},
        ),
    ],
)
def test_a_wrong_value_costs_only_itself(caplog, settings, good, bad, change):
    path = settings.settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    off = dict.fromkeys(OFF, False) if bad is OFF else {}
    path.write_text(json.dumps(good | off), "utf-8")
    expected = settings.load_settings()
    by_hand = json.dumps(good | bad)
    path.write_text(by_hand, "utf-8")
    assert settings.load_settings() == expected
    told = [(one.setting, one.value) for one in caplog.records]
    assert told == [(key, repr(value)) for key, value in bad.items()]

    saved = settings.save_settings(change)
    assert saved == replace(expected, **change) == settings.load_settings()
    [aside] = path.parent.glob(f"{path.name}.*")
    assert aside.read_text("utf-8") == by_hand
