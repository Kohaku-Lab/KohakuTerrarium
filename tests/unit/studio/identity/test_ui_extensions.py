"""``studio/identity/ui_extensions.py``: which packages may add to the page."""

import threading

import pytest

from kohakuterrarium.studio.identity import ui_extensions


@pytest.fixture(autouse=True)
def _fresh_cache():
    ui_extensions.invalidate_choices()
    yield
    ui_extensions.invalidate_choices()


def test_concurrent_writers_lose_no_choice():
    names = [f"pkg{i}" for i in range(24)]
    threads = [
        threading.Thread(target=ui_extensions.set_enabled, args=(n, i % 2 == 0))
        for i, n in enumerate(names)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    ui_extensions.invalidate_choices()
    assert ui_extensions.load_choices() == {n: i % 2 == 0 for i, n in enumerate(names)}
    # Taken back, a choice is the default again, and the others stay.
    ui_extensions.set_enabled("pkg1", None)
    ui_extensions.invalidate_choices()
    assert ui_extensions.is_enabled("pkg1") and not ui_extensions.is_enabled("pkg3")


@pytest.mark.parametrize("text", ["{not json", "[1, 2]", '{"pkg": "yes"}'])
def test_a_file_that_makes_no_sense_switches_nothing_off(text):
    ui_extensions.ui_extensions_path().write_text(text, encoding="utf-8")
    assert ui_extensions.load_choices() == {}
