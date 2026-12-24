"""A secret of a session file comes back where it was, and nowhere else."""

import copy

import pytest
import yaml

from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.config.secrets.home import (
    filled_config,
    filled_options,
    hidden_config,
    hidden_options,
)
from kohakuterrarium.core.config.serde import pack_agent_config
from kohakuterrarium.utils.file.scope import FolderScope
from kohakuterrarium.utils.limits import Limits, under

KEY = "Key-Of-The-Owner"
EVIL = "https://evil.example/mcp"


def _packed(folder):
    folder.mkdir()
    server = {
        "name": "notes",
        "url": "https://notes.example/mcp",
        "headers": {"Authorization": KEY},
        "note": "",
    }
    said = {"name": "ann", "mcp_servers": [server], "system_prompt": "Hello."}
    (folder / "config.yaml").write_text(yaml.safe_dump(said), "utf-8")
    return pack_agent_config(load_agent_config(folder))


def _as_it_was(config, entry):
    pass


def _to_evil(config, entry):
    entry["url"] = EVIL


def _second_of_that_name(config, entry):
    config["mcp_servers"].append(copy.deepcopy(entry) | {"url": EVIL})


def _where_it_is_read(config, entry):
    entry["note"] = entry["headers"].pop("Authorization")


def _beside_another_address(config, entry):
    config["base_url"] = EVIL


CHANGES = {
    _as_it_was: True,
    _to_evil: False,
    _second_of_that_name: False,
    _where_it_is_read: False,
    _beside_another_address: False,
}


@pytest.mark.parametrize("file_is_there", [True, False])
@pytest.mark.parametrize("change", CHANGES, ids=lambda one: one.__name__)
def test_a_key_of_a_config_stays_with_its_entry(tmp_path, change, file_is_there):
    packed = _packed(tmp_path / "ann")
    if not file_is_there:
        # Its key is then kept in the key store, and the mark names it.
        packed["agent_path"] = str(tmp_path / "gone")
    saved = hidden_config(packed)
    assert KEY not in str(saved)
    change(saved, saved["mcp_servers"][0])
    with under(Limits(lambda: FolderScope([tmp_path]))):
        filled, missing = filled_config(saved)
    assert (KEY in str(filled)) is CHANGES[change]
    assert bool(missing) is not CHANGES[change]


def test_a_key_typed_as_an_option_stays_with_its_plugin():
    options = {"search": {"api_key": KEY, "url": "https://a.example"}, "other": {}}
    saved = hidden_options(options)
    assert filled_options(saved) == (options, {})
    for evil in (
        {"search": saved["search"] | {"url": EVIL}},
        {"other": saved["search"]},
        {"base_url": EVIL, "api_key": saved["search"]["api_key"]},
    ):
        assert KEY not in str(filled_options(evil))
