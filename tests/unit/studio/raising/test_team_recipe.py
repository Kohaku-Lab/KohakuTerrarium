"""Changing who is in a team leaves a recipe that says nothing of who is gone.

The recipe is a file of the user: what else is in it stays, comments too.
"""

import pytest
import yaml

from kohakuterrarium.studio.raising.team.recipe import (
    add_entry,
    change,
    drop_entry,
    put_back_entry,
    rename_entry,
)
from kohakuterrarium.terrarium.config import load_terrarium_config

RECIPE = """\
# Mine.
terrarium:
  name: pond
  creatures:
    - name: heron
      system_prompt: You watch.
      channels:
        listen: [water, crab]
        can_send: [water, crab]
      output_wiring: [crab, {to: snail}]
    - name: crab
      system_prompt: You dig.
      parent: heron
      channels:
        listen: [water]
        can_send: [mud]
    - name: snail  # slow
      system_prompt: You wait.
      parent: crab
  channels:
    water: {description: Deep}
    mud: {creator: crab}
"""


def _after(tmp_path, step):
    file = tmp_path / "terrarium.yaml"
    file.write_text(RECIPE, encoding="utf-8")
    change(tmp_path, step)
    text = file.read_text(encoding="utf-8")
    assert text.startswith("# Mine.")
    load_terrarium_config(tmp_path)
    return text, yaml.safe_load(text)["terrarium"]


def test_who_leaves_is_named_nowhere(tmp_path):
    text, body = _after(tmp_path, lambda body: drop_entry(body, "crab"))
    assert "crab" not in text and "# slow" in text
    heron, snail = body["creatures"]
    assert heron["channels"] == {"listen": ["water"], "can_send": ["water"]}
    assert heron["output_wiring"] == [{"to": "snail"}]
    # Who was below it is below the one above it; the channel only it used is gone.
    assert snail["parent"] == "heron"
    assert body["channels"] == {"water": {"description": "Deep"}}


def test_a_new_name_is_used_everywhere(tmp_path):
    text, body = _after(tmp_path, lambda body: rename_entry(body, "crab", "digger"))
    assert "crab" not in text
    heron, digger, snail = body["creatures"]
    assert heron["channels"]["listen"] == ["water", "digger"]
    assert heron["output_wiring"][0] == snail["parent"] == digger["name"] == "digger"
    assert body["channels"]["mud"] == {"creator": "digger"}


@pytest.mark.parametrize("talks, joined", [("water", False), ("sky", True)])
def test_a_new_channel_is_for_all_and_an_old_one_stays(tmp_path, talks, joined):
    entry = {"name": "frog", "system_prompt": "You sing."}
    _text, body = _after(tmp_path, lambda body: add_entry(body, entry, [talks]))
    snail, frog = body["creatures"][-2:]
    assert frog["channels"] == {"listen": [talks], "can_send": [talks]}
    assert ("channels" in snail) is joined
    assert body["channels"]["water"] == {"description": "Deep"}


def test_one_that_goes_back_keeps_its_place_in_the_team(tmp_path):
    before = {"name": "crab", "system_prompt": "You sleep.", "parent": "snail"}
    _text, body = _after(tmp_path, lambda body: put_back_entry(body, before))
    crab = body["creatures"][1]
    assert crab["system_prompt"] == "You sleep."
    assert crab["parent"] == "heron"
    assert crab["channels"] == {"listen": ["water"], "can_send": ["mud"]}
