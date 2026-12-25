"""The user of the ktui journeys knows KT: no lesson opens and no package is recommended."""

import pytest

from kohakuterrarium.studio.identity.ui_prefs import keep_first
from kohakuterrarium.studio.lessons.kept import NEW
from kohakuterrarium.studio.setup.offers import put_away, recommended


@pytest.fixture(autouse=True)
def _knows_kt(request, _default_isolated_config_dir):
    name = request.module.__name__.rpartition(".")[2]
    if name.startswith("test_ktui") and name != "test_ktui_lessons":
        keep_first(NEW, False)
        for offer in recommended():
            put_away(offer.package)
