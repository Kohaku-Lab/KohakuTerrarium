"""The stored choices of the page: defaults below them, nothing lost, nothing left over."""

import json
import time
from pathlib import Path

import pytest

from kohakuterrarium.studio.identity.ui_prefs import (
    DEFAULTS,
    load_prefs,
    save_prefs,
)
from kohakuterrarium.utils.config_dir import config_dir


@pytest.fixture
def stored():
    return config_dir() / "ui_prefs.json"


@pytest.mark.parametrize(
    "text, own",
    [
        ('{"theme": "dark", "extra": 1}', {"theme": "dark", "extra": 1}),
        ("{not json", {}),
        ("[1, 2, 3]", {}),
    ],
)
def test_the_defaults_fill_what_the_file_does_not_say(stored, text, own):
    stored.write_text(text, encoding="utf-8")
    assert load_prefs() == {**DEFAULTS, **own}


def test_null_takes_a_choice_away_and_everything_else_stays(stored):
    # Layouts that no page reads any more are still the user's.
    kept = {"kt.presets.user": {"mine": {"id": "mine"}}, "kt.layout.trees": {"a": 1}}
    draft = "kt.chat.draft.inst.main"
    stored.write_text(json.dumps({**kept, draft: "half-typed"}), encoding="utf-8")
    save_prefs({"theme": "dark"})
    save_prefs({"theme": None, draft: None})
    on_disk = json.loads(stored.read_text(encoding="utf-8"))
    assert {key: on_disk[key] for key in kept} == kept
    assert "theme" not in on_disk and draft not in on_disk
    assert load_prefs()["theme"] == DEFAULTS["theme"]


def test_a_file_that_cannot_be_opened_is_not_written_over(stored, monkeypatch):
    save_prefs({"theme": "dark", "own": 1})

    def refuse(self, *_args, **_kwargs):
        raise PermissionError(str(self))

    with monkeypatch.context() as closed:
        closed.setattr(Path, "open", refuse)
        closed.setattr(time, "sleep", lambda _seconds: None)
        with pytest.raises(PermissionError):
            save_prefs({"kt-desktop-zoom": 1.5})
    assert (load_prefs()["theme"], load_prefs()["own"]) == ("dark", 1)
