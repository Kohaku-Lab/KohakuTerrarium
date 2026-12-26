"""The settings of drives in the inline terminal: changed by keys, saved, then used."""

import pytest

from kohakuterrarium.studio.identity.drive_settings.settings import load_settings
from kohakuterrarium.terminal.rich.dialogs.settings.drives import (
    DriveSettingsSection,
)


@pytest.fixture
def section():
    section = DriveSettingsSection(get_engine=lambda: None)
    section.reload()
    return section


def _use(section, **row):
    """Go to the row that has these values and press enter."""
    (at,) = (n for n, one in enumerate(section.rows) if row.items() <= one.items())
    while section.cursor != at:
        section.handle_key("down" if section.cursor < at else "up")
    section.handle_key("enter")


def test_what_is_changed_by_keys_is_saved_as_a_whole(section):
    _use(section, key="enabled", value=True)
    _use(section, key="max_active_per_creature")
    for _ in range(9):
        section.handle_key("backspace")
    for digit in "1x2":
        section.handle_text(digit)
    section.handle_key("enter")
    _use(section, name="goal", enabled=True)
    assert load_settings().runtime.enabled, "nothing is saved by itself"
    section.handle_text("s")
    assert section.flash.startswith("Saved.")
    saved = load_settings()
    assert (saved.runtime.enabled, saved.runtime.max_active_per_creature) == (False, 12)
    kinds = {name: kind.enabled for name, kind in saved.registrations.items()}
    assert kinds == {"generic": True, "goal": False}


@pytest.mark.parametrize(
    "turned_off, result", [(False, "restart_required"), (True, "applied_live")]
)
def test_without_an_engine_it_says_whether_the_saved_settings_hold(
    section, turned_off, result
):
    if turned_off:
        _use(section, key="enabled")
    section.handle_text("s")
    section.handle_text("a")
    assert section.apply_result["result"] == result
    assert section.render_body() is not None
