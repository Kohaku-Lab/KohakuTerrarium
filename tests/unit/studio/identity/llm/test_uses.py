"""Which settings still name a model of a provider that is deleted."""

import json

from kohakuterrarium.llm.profiles.removal import ModelUse
from kohakuterrarium.studio.gems.record.folder import GemFolder
from kohakuterrarium.studio.gems.record.model import Gem
from kohakuterrarium.studio.identity.llm.uses import uses_elsewhere
from kohakuterrarium.studio.identity.module_defaults import defaults_path
from kohakuterrarium.studio.identity.session_summary import save_settings


def test_every_setting_outside_the_model_file_is_found(tmp_path):
    save_settings({"model": "acme/fast"})
    defaults_path().write_text(
        json.dumps(
            {
                "plugin": {
                    "memory": {
                        "options": {"agent": {"model": "acme/big"}, "n": 3},
                        "watched_only": True,
                    }
                },
                "tool": {"search": {"options": {"models": ["acme/fast", "plain"]}}},
            }
        ),
        encoding="utf-8",
    )
    for account, model in (("1", "acme/big"), ("2", "")):
        gem = Gem(id="g", name=f"Gem {account}", model=model)
        GemFolder(tmp_path / account / "gems" / "g").save(gem)
    dirs = [tmp_path / account / "sessions" for account in ("1", "2", "none")]
    assert uses_elsewhere(dirs) == [
        ModelUse("summary", "", "acme/fast"),
        ModelUse("plugin", "memory", "acme/big"),
        ModelUse("tool", "search", "acme/fast"),
        ModelUse("gem", "Gem 1", "acme/big"),
    ]


def test_a_broken_file_does_not_stop_the_rest(tmp_path):
    defaults_path().write_text("{", encoding="utf-8")
    GemFolder(tmp_path / "gems" / "g").save(Gem(id="g", name="A", model="acme/big"))
    broken = tmp_path / "gems" / "h"
    broken.mkdir()
    (broken / "gem.json").write_text("{", encoding="utf-8")
    assert uses_elsewhere([tmp_path / "sessions"]) == [ModelUse("gem", "A", "acme/big")]
