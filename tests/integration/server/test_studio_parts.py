"""What Studio tells of a creature in words is read from it and from its base."""

import shutil
from pathlib import Path
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.routes.catalog import _deps as catalog_deps
from kohakuterrarium.utils.wording.language import LANGUAGES

HARVEST = """\
from kohakuterrarium.modules.tool.base import BaseTool, ToolResult


class Harvest(BaseTool):
    tool_name = "harvest"
    description = "Pick what is ripe."

    async def _execute(self, args, **kwargs):
        return ToolResult(output="picked")
"""
QUIET = """\
\"\"\"Says nothing after ten.\"\"\"

from kohakuterrarium.modules.plugin.base import BasePlugin


class QuietNight(BasePlugin):
    name = "quiet_night"
"""
FILES = {
    "kohaku.yaml": """\
name: garden
creatures:
  - name: gardener
    path: creatures/gardener
    description: Keeps a garden.
    description_i18n: {de: Hält einen Garten in Ordnung.}
""",
    "creatures/gardener/config.yaml": """\
name: gardener
system_prompt: You keep a garden.
tools: [read, {name: add_schedule, type: trigger}]
subagents: [worker]
plugins: [{name: permgate}]
triggers: [{type: timer, options: {interval: 3600}, prompt: Look at the plants.}]
memory: {enabled: false}
""",
    "creatures/picker/config.yaml": """\
name: Fruit picker
base_config: ../gardener
tools: [{name: harvest, type: custom, module: ./tools/harvest.py, class: Harvest}]
subagents: [{name: fern_expert, type: custom, description: Knows ferns., system_prompt: You know ferns.}]
plugins: [{name: quiet_night, type: custom, module: ./plugins/quiet_night.py, class: QuietNight}]
""",
    "creatures/picker/plugins/quiet_night.py": QUIET,
    "creatures/picker/tools/harvest.py": HARVEST,
    "terrariums/orchard/terrarium.yaml": """\
terrarium:
  name: orchard
  root: {name: head, base_config: ../../creatures/gardener}
  creatures: [{name: hand, base_config: ../../creatures/picker}]
""",
}


@pytest.fixture
def studio(tmp_path: Path):
    for name, text in FILES.items():
        file = tmp_path / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
    with TestClient(create_app()) as client:
        client.post(
            "/api/studio/workspace/open", json={"path": str(tmp_path)}
        ).raise_for_status()
        yield client
    catalog_deps.set_workspace(None)


def test_a_creature_is_told_with_what_it_has_from_its_base(studio):
    summary = studio.get("/api/studio/workspace").json()
    listed = {one["folder"]: one for one in summary["creatures"]}
    assert listed["picker"]["name"] == "Fruit picker"
    # Its own config says nothing about it, and the package does.
    assert listed["gardener"]["description"] == "Keeps a garden."
    assert set(listed["gardener"]["description_i18n"]) == {"de"}

    facts = studio.get("/api/studio/creatures/picker").json()["effective"]
    assert {"read", "add_schedule", "harvest"} <= set(facts["tools"])
    assert facts["own_tools"] == [
        {"name": "harvest", "description": "Pick what is ripe."}
    ]
    # Its own plugin and sub-agent say what they are for too, in their code or in the config.
    assert facts["own_plugins"] == [
        {"name": "quiet_night", "description": "Says nothing after ten."}
    ]
    assert facts["own_subagents"] == [
        {"name": "fern_expert", "description": "Knows ferns."}
    ]
    assert facts["wakers"] == ["add_schedule"]
    # A part that nobody has any more is told with the creature it is inherited from.
    gone = facts["gone"]["subagents"]["worker"]
    assert Path(gone["base"]) == Path(listed["gardener"]["path"])
    own = studio.get("/api/studio/creatures/gardener").json()["effective"]
    assert own["gone"]["subagents"]["worker"]["base"] == ""
    assert [(t["interval"], t["prompt"]) for t in facts["triggers"]] == [
        (3600, "Look at the plants.")
    ]
    assert "permgate" in facts["plugins"]
    assert (facts["remembers"], facts["compacts"]) == (False, True)

    # The plugins of KT are offered with what they do.
    offered = studio.get("/api/studio/catalog/plugins").json()
    assert next(one for one in offered if one["name"] == "permgate")["description"]
    # What KT brings is told to a person in the language of the page.
    for kind in ("tools", "subagents", "plugins", "triggers"):
        for one in studio.get(f"/api/studio/catalog/{kind}").json():
            if one["source"] == "builtin":
                assert set(LANGUAGES) <= set(one["description_i18n"]), one["name"]
    # Two of them are one entry, which says what each would do now.
    screens = {one["name"]: one["standing"] for one in offered if one.get("group")}
    assert screens == {"computer": "closed", "browser": "closed"}
    # Those with nothing for a user to decide are marked, so that no list offers them.
    unlisted = {one["name"] for one in offered if one["listed"] is False}
    assert {"permgate", "repeat_guard", "ui.apps"} <= unlisted
    assert not unlisted & {"budget", "sandbox", "computer", "browser"}

    (team,) = summary["terrariums"]
    assert team["members"] == ["head", "hand"]
    assert set(team["of_creatures"]) == {one["path"] for one in summary["creatures"]}


def test_two_windows_each_work_in_the_folder_they_show(studio, tmp_path):
    other = tmp_path / "茶 room"
    config = other / "creatures" / "gardener" / "config.yaml"
    config.parent.mkdir(parents=True)
    config.write_text("name: gardener\nsystem_prompt: You brew.\n", "utf-8")
    first, second = (
        {"X-KT-Folder": quote(str(folder), safe="")} for folder in (tmp_path, other)
    )
    studio.post("/api/studio/workspace/open", json={"path": str(other)})

    url = "/api/studio/creatures/gardener"
    mine = studio.get(url, headers=first).json()["config"]
    assert mine["system_prompt"] == "You keep a garden."
    saved = studio.put(
        url, headers=first, json={"config": {**mine, "description": "Typed on."}}
    )
    assert saved.status_code == 200, saved.text
    assert "Typed on." in (tmp_path / "creatures/gardener/config.yaml").read_text(
        "utf-8"
    )
    assert config.read_text("utf-8") == "name: gardener\nsystem_prompt: You brew.\n"
    assert studio.get("/api/studio/workspace", headers=second).json()["root"] == str(
        other
    )

    # A server that has started again needs no folder opened, and one that is gone is told.
    catalog_deps.set_workspace(None)
    assert studio.get(url, headers=first).json()["config"]["description"] == "Typed on."
    shutil.rmtree(other)
    gone = studio.get(url, headers=second)
    assert gone.status_code == 409 and gone.json()["detail"]["code"] == "no_workspace"
