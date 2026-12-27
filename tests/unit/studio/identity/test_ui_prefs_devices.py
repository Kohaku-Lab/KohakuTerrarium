"""What belongs to a device comes back to that one only; what goes with the user, to all."""

import json
import time

import pytest

from kohakuterrarium.studio.identity.ui_prefs import (
    DEFAULTS,
    THIS_COMPUTER,
    at_this_computer,
    devices_path,
    here,
    load_for,
    merge_devices,
    save_for,
    save_prefs,
)
from kohakuterrarium.studio.identity.ui_prefs.belongs import is_of_the_device
from kohakuterrarium.studio.identity.ui_prefs.devices import MOST_DEVICES

APP = ("browser:app", THIS_COMPUTER)
CHROME = ("browser:chrome", THIS_COMPUTER)
PHONE = ("paired:phone",)
SIZE = "kt-reading-size"


@pytest.fixture(autouse=True)
def _nobody_chooses_twice_in_a_millisecond(monkeypatch):
    began, looks = time.time_ns(), iter(range(10**6))
    monkeypatch.setattr(time, "time_ns", lambda: began + next(looks) * 1_000_000)


def seen(names, *keys, **more):
    values = load_for(names, **more).values
    return [values.get(key) for key in keys]


@pytest.mark.parametrize(
    "key, own",
    [
        ("kt.looks.size", True),
        ("kt.attention.notifyWaiting", True),
        ("kt.models.recent.host.user", False),
        ("kt.looksLike", False),
        ("kt.voice.talk", True),
        ("kt.voice.language", False),
        ("kt.offer.away.x", False),
    ],
)
def test_a_name_with_a_part_of_its_own_goes_where_its_family_does(key, own):
    assert is_of_the_device(key) is own


def test_a_device_gets_its_own_back_and_no_other_one():
    save_for(APP, {"theme": "dark", SIZE: "larger", "kt-locale": "ja"})
    assert seen(PHONE, "theme", SIZE, "kt-locale") == ["system", None, "ja"]
    assert load_for(PHONE).is_new and not load_for(APP).is_new

    save_for(PHONE, {SIZE: "smaller", "kt-locale": "de"})
    save_for(CHROME, {"theme": "light"})
    assert seen(PHONE, "theme", SIZE) == ["system", "smaller"]
    # Two browsers on this computer: each has its own, and what it lacks from the other.
    assert seen(APP, "theme", SIZE, "kt-locale") == ["dark", "larger", "de"]
    assert seen(CHROME, "theme", SIZE) == ["light", "larger"]
    # One that lost everything goes on with what was chosen last on this computer.
    assert seen((THIS_COMPUTER,), "theme", SIZE) == ["light", "larger"]

    save_for(APP, {"theme": None})
    assert seen(APP, "theme") == [DEFAULTS["theme"]]
    # Who cannot be told from others hears its own words and leaves nothing.
    kept = devices_path().read_text(encoding="utf-8")
    assert save_for((), {"theme": "light"})["theme"] == "light"
    assert devices_path().read_text(encoding="utf-8") == kept


def test_a_browser_that_tells_what_it_has_chooses_nothing_for_the_computer():
    save_for((THIS_COMPUTER,), {"theme": "dark"})
    save_for(CHROME, {"theme": "system", SIZE: "larger"}, told=True)
    assert seen((THIS_COMPUTER,), "theme", SIZE) == ["dark", None]
    assert seen(APP, "theme", SIZE) == ["dark", None]
    assert seen(CHROME, "theme", SIZE) == ["system", "larger"]
    # What the user chose there meanwhile stays, and does count for the computer.
    save_for(CHROME, {"theme": "light"})
    save_for(CHROME, {"theme": "system"}, told=True)
    assert seen(CHROME, "theme") == seen((THIS_COMPUTER,), "theme") == ["light"]


def test_a_phone_with_an_address_of_this_computer_is_not_the_computer():
    phone = ("browser:phone", at_this_computer("phone"))
    save_for(phone, {SIZE: "smaller"})
    assert here()[SIZE] == "smaller", "KT runs on a phone"
    save_for(APP, {"theme": "dark", SIZE: "larger"})
    assert seen(phone, "theme", SIZE) == ["system", "smaller"]
    assert seen(("browser:b", at_this_computer("tablet")), "theme") == ["system"]
    # Its browser was cleared.
    assert seen(("browser:c", at_this_computer("phone")), SIZE) == ["smaller"]
    assert here()[SIZE] == "larger"


def test_what_is_set_for_all_devices_counts_until_one_chooses_again():
    save_for(PHONE, {"theme": "light", SIZE: "smaller"})
    save_prefs({"theme": "dark"}, everywhere=True)
    assert seen(PHONE, "theme", SIZE) == ["dark", "smaller"]
    assert seen(("paired:new",), "theme") == ["dark"]
    save_for(PHONE, {"theme": "light"})
    assert seen(PHONE, "theme") == ["light"]
    assert seen(APP, "theme") == ["dark"]
    save_prefs({"theme": None}, everywhere=True)
    assert seen(PHONE, "theme") == [DEFAULTS["theme"]]


def test_the_look_all_had_in_common_stays_with_those_who_had_it():
    save_prefs({"theme": "dark", "kt.looks.size": "large"})
    both = ("theme", "kt.looks.size")
    assert seen(APP, *both) == ["dark", "large"]
    assert seen(PHONE, *both, is_known=True) == ["dark", "large"]
    assert seen(PHONE, *both) == ["system", None]
    save_for(APP, {"theme": "light"})
    assert seen(APP, *both) == seen((THIS_COMPUTER,), *both) == ["light", "large"]


def test_an_account_takes_over_the_newer_choice_of_each_device():
    save_for(PHONE, {"theme": "dark"}, 1)
    save_for(PHONE, {SIZE: "larger", "theme": "light"})
    save_for(APP, {"theme": "dark"}, 1)
    save_for(PHONE, {SIZE: "smaller"}, 1)
    merge_devices(None, 1)
    assert seen(PHONE, "theme", SIZE, user_id=1) == ["light", "smaller"]
    assert seen(APP, "theme", user_id=1) == ["dark"]
    assert load_for(PHONE, 2).is_new


@pytest.mark.parametrize(
    "text", ["{not json", "[1]", '{"paired:phone": {"theme": "dark"}, "x": 3}']
)
def test_a_damaged_file_costs_only_what_was_in_it(text):
    devices_path().write_text(text, encoding="utf-8")
    assert seen(PHONE, "theme") == ["system"]
    save_for(PHONE, {"theme": "dark"})
    assert seen(PHONE, "theme") == ["dark"]


def test_devices_that_come_once_do_not_push_out_this_computer():
    save_for(APP, {"theme": "dark"})
    known = {f"browser:{n}": {"theme": ["light", n]} for n in range(300)}
    kept = json.loads(devices_path().read_text(encoding="utf-8"))
    devices_path().write_text(json.dumps(kept | known), encoding="utf-8")
    save_for(PHONE, {"theme": "light"})
    kept = json.loads(devices_path().read_text(encoding="utf-8"))
    assert len(kept) == MOST_DEVICES and THIS_COMPUTER in kept and "browser:299" in kept
