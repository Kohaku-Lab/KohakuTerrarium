"""Unit tests for :mod:`kohakuterrarium.studio.identity.ui_prefs`."""

import json

import pytest

from kohakuterrarium.studio.identity.ui_prefs import (
    DEFAULTS,
    load_prefs,
    save_prefs,
)


@pytest.fixture(autouse=True)
def _redirect_path(tmp_path, monkeypatch):
    """Isolate ui_prefs via ``KT_CONFIG_DIR`` — never touch the real home.

    ``ui_prefs.py`` resolves its path through ``config_dir()``; the env
    var is the documented isolation seam.
    """
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    return tmp_path / "ui_prefs.json"


# ── load_prefs ───────────────────────────────────────────────────


class TestLoadPrefs:

    def test_merges_over_defaults(self, _redirect_path):
        _redirect_path.write_text(json.dumps({"theme": "dark", "extra": 1}))
        out = load_prefs()
        assert out["theme"] == "dark"
        assert out["extra"] == 1
        # Defaults still present for fields the file didn't override.
        assert out["nav-expanded"] is True

    def test_malformed_file_falls_back_to_defaults(self, _redirect_path):
        _redirect_path.write_text("{not json")
        out = load_prefs()
        assert out == DEFAULTS

    def test_non_dict_root_falls_back(self, _redirect_path):
        _redirect_path.write_text(json.dumps([1, 2, 3]))
        out = load_prefs()
        assert out == DEFAULTS


# ── save_prefs ───────────────────────────────────────────────────


class TestSavePrefs:

    def test_null_value_deletes_key(self, _redirect_path):
        # The frontend's ``removeHybridPref`` sends ``null`` — the key
        # must drop out of the file instead of persisting as JSON null
        # litter (one entry per removed chat-draft/tab key, forever).
        save_prefs({"kt.chat.draft.inst.main": "half-typed"})
        save_prefs({"kt.chat.draft.inst.main": None})
        on_disk = json.loads(_redirect_path.read_text(encoding="utf-8"))
        assert "kt.chat.draft.inst.main" not in on_disk

    def test_null_on_default_key_resets_to_default(self, _redirect_path):
        save_prefs({"theme": "dark"})
        result = save_prefs({"theme": None})
        # Dropped from the response/merged view…
        assert "theme" not in result
        # …and the next load falls back to the default.
        assert load_prefs()["theme"] == DEFAULTS["theme"]

    def test_layouts_no_page_reads_any_more_stay_stored(self, _redirect_path):
        saved = {
            "kt.presets.user": {"mine": {"id": "mine"}},
            "kt.layout.trees": {"a": 1},
        }
        _redirect_path.write_text(json.dumps(saved), encoding="utf-8")
        save_prefs({"theme": "dark"})
        on_disk = json.loads(_redirect_path.read_text(encoding="utf-8"))
        assert {key: on_disk[key] for key in saved} == saved
