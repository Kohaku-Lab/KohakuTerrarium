"""Unit tests for :mod:`kohakuterrarium.studio.gems.view`."""

import pytest

from kohakuterrarium.studio.gems.host.gem import ASKED
from kohakuterrarium.studio.gems.record.model import Gem, GemState
from kohakuterrarium.studio.gems.record.settings import GemSettings
from kohakuterrarium.studio.manage.record.work import WorkItem
from kohakuterrarium.studio.gems.rhythm.plan import causes
from kohakuterrarium.studio.gems.view import why

DAY = 86400.0


@pytest.mark.parametrize("chosen", ["", "look at the tests"])
def test_every_reason_of_the_plan_has_a_kind(chosen):
    state = GemState(last_wake=DAY, failures=1, chosen_at=DAY, chosen_for=chosen)
    items = [
        WorkItem("w1", "tidy up"),
        WorkItem("w2", "a: b", wake={"kind": "daily", "at": "08:30"}),
    ]
    gem = Gem("ruby", "Ruby", settings=GemSettings(rhythm="steady"), state=state)
    gem.settings.slots = ["09:00", "13:00", "21:00"]
    found = {
        w["kind"]: w["text"] for c in causes(gem, items, DAY) for w in [why(c.reason)]
    }
    assert "other" not in found
    assert found["chosen"] == chosen and found["item"] == "a: b"
    assert {"morning", "look", "day", "again", "list"} <= set(found)


def test_a_reason_nobody_knows_keeps_its_words():
    assert why(ASKED) == {"kind": "asked", "text": ""}
    assert why("something else") == {"kind": "other", "text": "something else"}
