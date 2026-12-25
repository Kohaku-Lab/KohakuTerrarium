"""The user's choice of places, as it stands in ``computer.json``."""

import asyncio
import json
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from kohakuterrarium.computer.settings import (
    ComputerSettings,
    load_settings,
    save_settings,
    settings_path,
)
from kohakuterrarium.errors import InvalidRequestError
from tests.helpers.waiting import wait_until


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "home"))


def test_nothing_is_chosen_at_first():
    assert load_settings() == ComputerSettings(places=(), network=True)


def test_saving_changes_only_what_is_given():
    save_settings({"places": ["linux.docker", "linux.docker"], "network": False})
    saved = save_settings({"project_folder": False})
    assert saved == ComputerSettings(("linux.docker",), False, False)
    assert load_settings() == saved


@pytest.mark.parametrize("wrong", [{"places": "linux"}, {"network": "no"}])
def test_a_wrong_value_changes_nothing(wrong):
    save_settings({"places": ["android"]})
    with pytest.raises(InvalidRequestError):
        save_settings(wrong)
    assert load_settings().places == ("android",)


@pytest.mark.parametrize("text", ["{", "[]", '{"places": 3}'])
def test_an_unreadable_file_chooses_no_place(text):
    save_settings({})
    settings_path().write_text(text, encoding="utf-8")
    assert load_settings().places == ()


async def test_the_event_loop_waits_for_no_disk_and_still_hears_of_a_change():
    save_settings({"places": ["android"]})
    settings_path().write_text(json.dumps({"places": ["macos"]}), encoding="utf-8")
    disk = threading.Event()
    loop = asyncio.get_running_loop()
    loop.set_default_executor(ThreadPoolExecutor(1))
    loop.run_in_executor(None, disk.wait)
    assert load_settings().places == ("android",)
    disk.set()
    await wait_until(lambda: load_settings().places == ("macos",))
    assert (await asyncio.to_thread(load_settings)).places == ("macos",)
