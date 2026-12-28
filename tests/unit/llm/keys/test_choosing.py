"""Which of several keys is asked, and what older files and an older KT make of them."""

import json
import time

import pytest
import yaml

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.llm.keys import editing
from kohakuterrarium.llm.keys.choosing import first_usable, next_usable, returns_at
from kohakuterrarium.llm.keys.states import (
    LIMITED,
    SPENT,
    WRONG,
    KeyState,
    note_refused,
    state_of,
)
from kohakuterrarium.llm.keys.using import key_fault
from kohakuterrarium.llm.profiles import api_keys
from kohakuterrarium.llm.profiles.api_keys import (
    ApiKey,
    KeyList,
    drop_api_keys,
    local_key_list,
    pick_key,
    save_api_key,
)
from kohakuterrarium.llm.recovery.service import ServiceAnswer

VARIABLE = "OPENAI_API_KEY"


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.delenv(VARIABLE, raising=False)
    return tmp_path


def _list(states: str, *, rotate: bool = True) -> KeyList:
    """Keys a, b, c …, each as its letter in ``states`` says: ``.`` works, ``S`` is spent,
    ``W`` wrong, and a digit rests for so many minutes."""
    now, keys = time.time(), []
    for name, letter in zip("abcdef", states):
        known = None
        if letter.isdigit():
            known = KeyState(LIMITED, now + 60 * int(letter), now, told=True)
        elif letter != ".":
            known = KeyState({"S": SPENT, "W": WRONG}[letter], now + 3600, now)
        keys.append(ApiKey(f"key-{name}", name, name.upper(), known))
    return KeyList("openai", tuple(keys), rotate)


@pytest.mark.parametrize(
    "states, wanted, rotate, first",
    [
        ("...", "", True, "a"),
        ("5..", "", True, "b"),
        ("SW.", "", True, "c"),
        ("...", "c", True, "c"),
        ("..5", "C", True, "a"),
        ("...", "nobody", True, "a"),
        # None may be asked: the one that is back first, else the first of all.
        ("S52", "", True, "c"),
        ("SW", "", True, "a"),
        ("SW", "b", True, "b"),
        # Without the switch the first or the chosen one stays.
        ("5..", "", False, "a"),
        (".S.", "b", False, "b"),
    ],
)
def test_the_first_key_that_may_be_asked(states, wanted, rotate, first):
    assert first_usable(_list(states, rotate=rotate), wanted).id == first


@pytest.mark.parametrize(
    "states, wanted, tried, rotate, after",
    [
        ("S..", "", "a", True, "b"),
        ("S5.", "", "a", True, "c"),
        (".W.", "b", "b", True, "a"),
        ("S5", "", "a", True, None),
        ("55", "", "ab", True, None),
        # One that was spent before is asked again while none rests: it may be paid now.
        ("SS", "", "a", True, "b"),
        ("SS", "", "ab", True, None),
        ("S..", "", "a", False, None),
    ],
)
def test_the_key_that_takes_over(states, wanted, tried, rotate, after):
    found = next_usable(_list(states, rotate=rotate), wanted, set(tried))
    assert (found and found.id) == after


def test_a_key_that_rested_comes_back_by_itself():
    found, now = _list("52."), time.time()
    assert returns_at(found) == pytest.approx(now + 120, abs=5)
    assert returns_at(_list("5")) is None
    order = [first_usable(found, now=now + 60 * m).id for m in (0, 3, 6)]
    assert order == ["c", "b", "a"]


@pytest.mark.parametrize(
    "status, body, means",
    [
        (401, {"message": "No."}, (WRONG, None)),
        (400, {"message": "API key not valid. Please pass one."}, (WRONG, None)),
        (402, {"message": "Requires more credits"}, (SPENT, None)),
        (429, {"message": "x", "code": "insufficient_quota"}, (SPENT, None)),
        (403, {"message": "Key limit exceeded (monthly limit)."}, (SPENT, None)),
        (429, {"message": "Quota exceeded for this project."}, (SPENT, None)),
        (429, {"message": "Quota exceeded. Please retry in 20s."}, (LIMITED, 20)),
        (429, {"message": "Too many requests"}, (LIMITED, None)),
        (403, {"message": "insufficient permissions for this model"}, None),
        (500, {"message": "Internal error"}, None),
        (529, {"message": "Overloaded"}, None),
        (400, {"message": "Unknown parameter"}, None),
    ],
)
def test_what_a_refusal_says_of_the_key(status, body, means):
    found = key_fault(ServiceAnswer(status, body))
    if means is None or means[1] is None:
        assert found == means
        return
    assert found[0] == means[0]
    assert found[1] == pytest.approx(time.time() + means[1], abs=5)


def _names(provider: str = "openai") -> list[str]:
    return [key.secret for key in local_key_list(provider, VARIABLE).keys]


def _file(folder, name: str = "api_keys.yaml") -> dict:
    return yaml.safe_load((folder / name).read_text("utf-8"))


def test_an_older_kt_finds_its_key_and_what_it_does_is_taken_over(folder):
    """Its view is ``api_keys.yaml``, where it knows one name: that of the provider."""
    (folder / "api_keys.yaml").write_text("openai: old\nmimo: other\n", "utf-8")
    second = editing.add("openai", "second", "Second", VARIABLE)
    third = editing.add("openai", "third", "Second", VARIABLE)
    names = [key.name for key in local_key_list("openai").keys]
    assert names == ["", "Second", "Second (2)"]
    assert _file(folder)["openai"] == "old"
    editing.put_in_order("openai", [third], VARIABLE)
    assert _names() == ["third", "old", "second"] and _file(folder)["openai"] == "third"

    # It replaces its one key, and then deletes it.
    (folder / "api_keys.yaml").write_text(
        yaml.safe_dump({**_file(folder), "openai": "newer"}), "utf-8"
    )
    assert _names() == ["newer", "old", "second"]
    left = {name: key for name, key in _file(folder).items() if name != "openai"}
    (folder / "api_keys.yaml").write_text(yaml.safe_dump(left), "utf-8")
    assert _names() == ["old", "second"]
    editing.rename("openai", second, "Mine", VARIABLE)
    assert _file(folder)["openai"] == "old"

    drop_api_keys("openai")
    assert _file(folder) == {"mimo": "other"}
    assert json.loads((folder / "key-lists.json").read_text()) == {}


def test_the_key_of_the_environment_stays_the_first(monkeypatch, folder):
    monkeypatch.setenv(VARIABLE, "from-outside")
    added = editing.add("openai", "added", "Mine", VARIABLE)
    assert _names() == ["from-outside", "added"]
    # A KT of before would take a stored key first: there is none under that name.
    assert "openai" not in _file(folder)
    editing.put_in_order("openai", [added], VARIABLE)
    assert _names() == ["added", "from-outside"]
    assert _file(folder)["openai"] == "added"
    with pytest.raises(ValueError):
        editing.replace_secret("openai", api_keys.ENVIRONMENT, "x", VARIABLE)
    editing.remove("openai", api_keys.ENVIRONMENT, VARIABLE)
    assert _names() == ["added"]
    # One key alone is as it always was: the variable counts once none is stored.
    save_api_key("openai", "")
    assert _names() == ["from-outside"]


def test_what_cannot_be_read_is_not_written_over(folder):
    save_api_key("openai", "first")
    editing.add("openai", "second", "Second")
    (folder / "key-lists.json").write_text("{", "utf-8")
    before = (folder / "api_keys.yaml").read_text("utf-8")
    with pytest.raises(ConfigError):
        editing.add("openai", "third", "Third")
    # Meanwhile the first key goes on working.
    assert pick_key("openai").secret == "first"
    assert (folder / "api_keys.yaml").read_text("utf-8") == before
    assert (folder / "key-lists.json").read_text("utf-8") == "{"


def test_a_changed_key_begins_anew(folder):
    save_api_key("openai", "a-secret-of-the-user")
    key = local_key_list("openai").keys[0]
    note_refused("openai", key, SPENT)
    assert state_of("openai", key).kind == SPENT
    assert key.secret not in (folder / "key-states.json").read_text("utf-8")
    save_api_key("openai", "another")
    assert state_of("openai", local_key_list("openai").keys[0]) is None
