"""``studio/gems/record/settings.py``."""

import pytest

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.gems.record.settings import GemSettings


def test_a_file_with_strange_values_keeps_the_defaults():
    settings = GemSettings.from_dict(
        {"rhythm": "off", "slots": ["25:00"], "collect_seconds": 3, "later": 1}
    )
    assert settings.rhythm == "day"
    assert settings.slots == []
    assert settings.collect_seconds == 3
    assert GemSettings.from_dict("broken") == GemSettings()


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("rhythm", "never"),
        ("timezone", "Mars/Base"),
        ("timezone", 3),
        ("slots", "09:00"),
        ("quiet_from", "8:00"),
        ("steady_minutes", 0),
        ("steady_minutes", True),
        ("retry_minutes", [0]),
        ("unopened_results", 0),
        ("off", True),
    ],
)
def test_change_takes_all_or_nothing(name, value):
    settings = GemSettings()
    with pytest.raises(InvalidRequestError, match=name):
        settings.change({"rhythm": "patrol", name: value})
    assert settings == GemSettings()


def test_change():
    settings = GemSettings()
    settings.change({"timezone": "Asia/Taipei", "slots": ["07:30"]})
    assert (settings.timezone, settings.slots) == ("Asia/Taipei", ["07:30"])
