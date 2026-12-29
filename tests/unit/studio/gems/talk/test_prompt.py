"""``studio/gems/talk/prompt.py``."""

import json
import re

import pytest

from kohakuterrarium.builtins.plugins.gems.specs import TOOL_SPECS
from kohakuterrarium.studio.gems.record.model import Gem, GemState
from kohakuterrarium.studio.gems.record.settings import RHYTHMS, GemSettings
from kohakuterrarium.studio.gems.rhythm import plan
from kohakuterrarium.studio.gems.talk.prompt import RHYTHM, prompt
from kohakuterrarium.studio.gems.talk.wake_text import wake_text
from kohakuterrarium.studio.manage.catalog import OWN_KIND

BROWSER, COMPUTER = "a browser", "a computer"


def test_what_the_user_set_is_in_it_and_nothing_empty():
    bare = prompt(Gem(id="ruby", name="Ruby Red", purpose=" "))
    for absent in (
        "own words",
        "care most",
        "Other Gems",
        "sticker",
        "figure",
        "\n\n\n",
    ):
        assert absent not in bare
    gem = Gem(id="ruby", name="Ruby", purpose=" keep {name} {0} ")
    gem.looks_after = ["C:/a", "C:/b"]
    gem.settings = GemSettings(rhythm="patrol")
    full = prompt(gem, others=["Jade", "Opal"], stickers=True, acts=["wave"])
    assert "keep {name} {0}\n" in full and "C:/a, C:/b" in full
    assert "Jade, Opal" in full and "[sticker: " in full and ": wave." in full
    assert RHYTHM["patrol"] in full and set(RHYTHM) == set(RHYTHMS)


@pytest.mark.parametrize("browser", [True, False])
@pytest.mark.parametrize("computer", [True, False])
def test_it_speaks_only_of_the_screens_it_has(browser, computer):
    text = prompt(Gem(id="ruby", name="Ruby"), browser=browser, computer=computer)
    assert (BROWSER in text, COMPUTER in text) == (browser, computer)
    assert ("take over" in text) == (browser or computer)


def test_it_is_the_same_at_every_wake():
    gem = Gem(id="ruby", name="Ruby")
    before = prompt(gem)
    gem.state = GemState(last_wake=5, failures=3, error="x", chosen_at=9)
    assert prompt(gem) == before


def test_it_is_told_of_no_trade():
    """It is an assistant: neither its task nor what it may not do is about programs."""
    gem = Gem(id="ruby", name="Ruby")
    told = [prompt(gem, browser=True, computer=True, stickers=True, others=["Jade"])]
    told += [path.read_text(encoding="utf-8") for path in OWN_KIND.glob("*.md")]
    told.append(json.dumps(TOOL_SPECS))
    for reason in (plan.FIRST, plan.MORNING, plan.LOOK, plan.EVENING, plan.WEEK, "x"):
        nothing = {"since": None, "news": [], "items": [], "states": {}}
        told.append(wake_text(gem, now=1.0, reasons=[reason], **nothing))
    trade = (
        r"(?i)\b(cod(e|ing)|commits?|branch(es)?|git|tests?|repositor(y|ies)|merge)\b"
    )
    assert re.findall(trade, "\n".join(told)) == []
