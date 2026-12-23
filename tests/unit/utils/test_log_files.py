"""Unit tests for ``utils/log_files.py``, its command and its route."""

import argparse
import logging
import os
import subprocess
import sys
import threading
import time
from functools import partial

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.__main__ import main as kt_main
from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.routes.identity.logs import router
from kohakuterrarium.cli.config.config import config_cli
from kohakuterrarium.cli.entry.cli import legacy_main as legacy_cli
from kohakuterrarium.cli.entry.tui import legacy_main as legacy_tui
from kohakuterrarium.cli.parser.config import add_config_subparser
from kohakuterrarium.utils import log_files
from kohakuterrarium.utils.log_files import (
    LogSettings,
    Removed,
    load_settings,
    remove_old_log_files,
    save_settings,
)
from kohakuterrarium.utils.logging import LOG_NAME, _make_log_filename

DAY = 24 * 60 * 60


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    logs = tmp_path / "logs"
    logs.mkdir()
    return logs


@pytest.fixture
def ended():
    """The id of a process that has ended."""
    process = subprocess.Popen([sys.executable, "-c", ""])
    process.wait()
    return process.pid


def put(folder, name, days, text="line\n"):
    path = folder / name
    path.write_text(text, "utf-8")
    os.utime(path, (time.time() - days * DAY,) * 2)
    return path


def named(pid, number=0):
    return f"2026-01-02_0304{number:02}_pid{pid}_0a1b2c3d.log"


def test_the_names_kt_gives_are_the_ones_it_deletes():
    assert LOG_NAME.fullmatch(_make_log_filename())["pid"] == str(os.getpid())


def test_what_is_older_than_the_settings_say_goes_and_the_rest_stays(folder, ended):
    old = put(folder, named(ended, 1), 31, "12345")
    empty = put(folder, named(ended, 2), 2, "")
    kept = [
        put(folder, named(ended, 3), 29),
        put(folder, named(ended, 4), 0.5, ""),
        put(folder, named(os.getpid(), 5), 90),
        put(folder, named(os.getpid(), 6), 90, ""),
        put(folder, "launcher.log", 90),
        put(folder, "crawl4ai.log", 90),
        put(folder, named(ended, 7) + ".1", 90),
        put(folder, "my_" + named(ended, 7), 90),
        put(folder.parent, named(ended, 8), 90),
    ]
    below = folder / "old"
    below.mkdir()
    kept.append(put(below, named(ended, 9), 90))
    a_folder = folder / named(ended, 10)
    a_folder.mkdir()
    os.utime(a_folder, (time.time() - 90 * DAY,) * 2)

    assert remove_old_log_files() == Removed(files=2, size=5)
    assert not old.exists() and not empty.exists()
    assert all(path.exists() for path in [*kept, a_folder])


def test_the_number_of_days_is_followed_and_zero_keeps_all(folder, ended):
    first = put(folder, named(ended, 1), 400)
    empty = put(folder, named(ended, 2), 400, "")
    save_settings({"keep_days": 0})
    assert remove_old_log_files() == Removed()
    save_settings({"keep_days": 500})
    assert remove_old_log_files() == Removed(1, 0)
    assert first.exists() and not empty.exists()
    save_settings({"keep_days": 399})
    remove_old_log_files()
    assert not first.exists()


def test_settings_that_cannot_be_read_delete_nothing(folder, ended):
    old = put(folder, named(ended), 400)
    for text in ("{", "[]", '{"keep_days": -1}', '{"keep_days": "7"}'):
        (folder.parent / "logs.json").write_text(text, "utf-8")
        assert load_settings() == LogSettings(0)
        assert remove_old_log_files() == Removed()
    assert old.exists()


def _link(link, target, *, to_folder=False):
    try:
        link.symlink_to(target, target_is_directory=to_folder)
    except OSError:
        pytest.skip("this account may not make links")


def test_a_link_and_what_it_leads_to_stay(folder, ended, tmp_path):
    target = put(tmp_path, "elsewhere.log", 90)
    link = folder / named(ended)
    _link(link, target)
    os.utime(target, (time.time() - 90 * DAY,) * 2)
    if os.utime in os.supports_follow_symlinks:
        os.utime(link, (time.time() - 90 * DAY,) * 2, follow_symlinks=False)
    remove_old_log_files()
    assert link.is_symlink() and target.exists()


@pytest.mark.skipif(sys.platform != "win32", reason="junctions are of Windows")
def test_a_log_folder_that_is_a_junction_is_left_alone(folder, ended, tmp_path):
    target = tmp_path / "elsewhere"
    target.mkdir()
    old = put(target, named(ended), 90)
    folder.rmdir()
    made = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(folder), str(target)], capture_output=True
    )
    assert made.returncode == 0
    assert remove_old_log_files() == Removed()
    assert old.exists()


def test_a_log_folder_that_is_a_link_is_left_alone(folder, ended, tmp_path):
    target = tmp_path / "elsewhere"
    target.mkdir()
    old = put(target, named(ended), 90)
    folder.rmdir()
    _link(folder, target, to_folder=True)
    assert remove_old_log_files() == Removed()
    assert old.exists()


def test_a_file_that_cannot_be_deleted_stays_and_the_others_go(
    folder, ended, monkeypatch
):
    stuck = put(folder, named(ended, 1), 90)
    gone = put(folder, named(ended, 2), 90, "x" * 200_000)
    unlink = os.unlink

    def refuse(path, **more):
        if path == stuck:
            raise PermissionError(13, "in use", str(path))
        unlink(path, **more)

    monkeypatch.setattr(os, "unlink", refuse)
    records = []
    monkeypatch.setattr(log_files.logger, "handle", records.append)
    assert remove_old_log_files() == Removed(1, 200_000)
    remove_old_log_files()
    assert stuck.exists() and not gone.exists()
    [said] = records
    assert (said.levelno, said.files, said.size_mb) == (logging.INFO, 1, 0.2)


def test_no_log_folder_is_no_fault(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "new"))
    assert remove_old_log_files() == Removed()
    assert not (tmp_path / "new").exists()


def test_the_start_does_not_wait_and_one_thread_does_it_every_day(monkeypatch):
    waits, looked = [], []
    monkeypatch.setattr(log_files, "_started", type(log_files._started)())

    class Ends(BaseException):
        pass

    def sleep(seconds):
        waits.append(seconds)
        if len(waits) == 3:
            raise Ends

    def look():
        looked.append(list(waits))
        if len(looked) == 1:
            raise RuntimeError("a disk that went away")

    made = []
    monkeypatch.setattr(log_files.time, "sleep", sleep)
    monkeypatch.setattr(log_files, "remove_old_log_files", look)
    monkeypatch.setattr(
        log_files.threading,
        "Thread",
        lambda **how: made.append(how) or type("T", (), {"start": lambda self: None})(),
    )
    log_files.keep_log_folder_small()
    log_files.keep_log_folder_small()
    [how] = made
    assert how["daemon"] and not looked
    with pytest.raises(Ends):
        how["target"]()
    assert looked == [[30], [30, DAY]]


def _server():
    with TestClient(create_app()):
        pass


def _command(main, *words):
    with pytest.raises(SystemExit):
        main([*words, "--help"])


def _kt():
    sys.argv = ["kt", "--version"]
    kt_main()


@pytest.mark.parametrize(
    "start",
    [_server, _kt, partial(_command, legacy_cli), partial(_command, legacy_tui)],
    ids=["server", "kt", "cli", "tui"],
)
def test_every_program_that_may_run_for_a_while_starts_it(start, folder, monkeypatch):
    runs = threading.Event()
    monkeypatch.setattr(log_files, "_started", threading.Event())
    monkeypatch.setattr(log_files, "_every_day", runs.set)
    monkeypatch.setattr(sys, "argv", sys.argv)
    start()
    assert runs.wait(10)


def test_the_command_and_the_route_store_the_same_setting(folder, capsys):
    parser = argparse.ArgumentParser()
    add_config_subparser(parser.add_subparsers())

    def run(*words):
        return config_cli(parser.parse_args(["config", "logs", *words]))

    assert run() == 0
    assert "keep_days: 30" in capsys.readouterr().out
    assert run("set", "keep_days", "7") == 0
    for bad in ("many", "²", "1.5"):
        assert run("set", "keep_days", bad) == 1
        assert "logs.keep_days must be" in capsys.readouterr().out

    app = FastAPI()
    app.include_router(router, prefix="/api/settings")
    app.dependency_overrides[verify_admin_token] = lambda: None
    url = "/api/settings/logs"
    with TestClient(app) as client:
        assert client.get(url).json() == {"keep_days": 7}
        for bad in (-1, True, "7", 1.5):
            refused = client.put(url, json={"keep_days": bad})
            assert refused.status_code == 400
            assert "logs.keep_days" in refused.json()["detail"]
        assert client.put(url, json={"keep_days": 0}).json() == {"keep_days": 0}
        assert client.put(url, json={"keep_days": None}).json() == {"keep_days": 30}
    assert run("set", "keep_days", "default") == 0
    assert load_settings() == LogSettings()
