"""What a user deletes in Studio goes at once, hurts no conversation, and can come back."""

import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml

from kohakuterrarium.api.upkeep import old_deleted
from kohakuterrarium.packages.install import install_package
from tests.integration.server.test_raising import (  # noqa: F401
    BREW,
    ScriptEntry,
    _Model,
    _Studio,
    studio,
)

pytestmark = pytest.mark.timeout(60)

FILES = {
    "kohaku.yaml": """\
name: shop
creatures:
  - name: clerk  # the first
    description: Knows tea.
  - name: twin
tools:
  - {name: brew, module: modules.tools.brew, class: Brew}
  - {name: steep, module: modules.tools.brew, class: Brew}
""",
    "modules/tools/brew.py": BREW,
    "modules/tools/brew.md": "Brews tea.\n",
    "creatures/clerk/config.yaml": """\
name: clerk
system_prompt_file: prompts/system.md
tools:
  - {name: brew, type: custom, module: ../../modules/tools/brew.py, class: Brew}
  - {name: pour, type: custom, module: ./pour.py, class: Pour}
""",
    "creatures/clerk/prompts/system.md": "You are the clerk.",
    "creatures/clerk/pour.py": BREW.replace("brew", "pour")
    .replace("Brew", "Pour")
    .replace("4 minutes", "poured"),
    "creatures/clerk/notes of mine.txt": "kept with it",
    "creatures/twin/config.yaml": "name: twin\nbase_config: ../clerk\n",
    "terrariums/crew/terrarium.yaml": """\
terrarium:
  name: crew
  creatures:
    - {name: first, base_config: ../../creatures/clerk}
""",
}


def _files(root: Path) -> dict[str, bytes]:
    return {
        one.relative_to(root).as_posix(): one.read_bytes()
        for one in root.rglob("*")
        if one.is_file() and "__pycache__" not in one.parts
    }


class _Talk:
    """A conversation with a creature, as the chat has it."""

    def __init__(self, page: _Studio, folder: Path) -> None:
        self.page = page
        where = {"config_path": str(folder), "pwd": str(page.root.parent)}
        self._is(page.ask("POST", "/sessions/active/creature", **where))
        self.saved = self._row()["saved_name"]

    def _is(self, session: dict[str, Any]) -> None:
        self.id = session["session_id"]
        self.creature = session["creatures"][0]["creature_id"]

    def _row(self) -> dict[str, Any]:
        rows = self.page.ask("GET", "/sessions/open")
        return next(one for one in rows if one["runtime_id"] == self.id)

    def uses(self, tool: str) -> str:
        """Have the creature use ``tool``; what the tool answers."""
        _Model.trial[:] = [ScriptEntry(calls=[(tool, {"tea": "oolong"})])]
        base = f"/sessions/{self.id}/creatures/{self.creature}"
        self.page.ask("POST", f"{base}/chat", message="Tea, please")
        events = self.page.ask("GET", f"{base}/history")["events"]
        told = [one for one in events if one.get("type") == "tool_result"]
        return str(told[-1].get("output") or told[-1].get("error"))

    def sleeps(self) -> None:
        self.page.ask("DELETE", f"/sessions/active/{self.id}")

    def wakes(self) -> None:
        self.page.ask("POST", f"/sessions/{self.saved}/resume")
        self._is(self.page.ask("GET", f"/sessions/active/{self.id}"))


@pytest.fixture
def shop(studio):  # noqa: F811
    for name, text in FILES.items():
        file = studio.root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(text.encode())
    return studio


def _names(page: _Studio, kind: str) -> dict[str, list[str]]:
    """What the cards of Studio show, each with what it lacks."""
    summary = page.ask("GET", "/studio/workspace")
    rows = summary[kind]
    return {one["name"]: [lost["name"] for lost in one["lacks"]] for one in rows}


def test_a_deleted_creature_hurts_nobody_and_comes_back(shop):
    before, folder = _files(shop.root), shop.root / "creatures" / "clerk"
    shop.name = "clerk"
    face = shop.raising()["looks"][""]
    assert shop.say("trial", "Hello") == "You are the clerk. (1)"
    awake, asleep = _Talk(shop, folder), _Talk(shop, folder)
    assert awake.uses("pour") == "oolong: poured"
    asleep.sleeps()

    gem = {"name": "Mira", "creature": str(folder), "purpose": "Tea"}
    shop.ask("POST", "/gems", **gem)
    gone = shop.ask("DELETE", "/studio/creatures/clerk")
    assert (gone["name"], gone["days"]) == ("clerk", 30)
    assert gone["users"] == {"creatures": ["twin"], "teams": ["crew"], "gems": ["Mira"]}
    assert not folder.exists() and Path(gone["place"]) == folder.resolve()
    # It is off the lists, and who is built on it says so.
    assert _names(shop, "creatures") == {"twin": ["clerk"]}
    assert _names(shop, "terrariums") == {"crew": ["clerk"]}
    listed = yaml.safe_load((shop.root / "kohaku.yaml").read_text("utf-8"))
    assert [one["name"] for one in listed["creatures"]] == ["twin"]

    # Who starts the team, or what is built on it, hears who is missing and the way back.
    for kind, folder_of in (
        ("terrarium", "terrariums/crew"),
        ("creature", "creatures/twin"),
    ):
        asked = {"config_path": str(shop.root / folder_of)}
        refused = shop.ask("POST", f"/sessions/active/{kind}", 400, **asked)
        for told, way in (
            (refused["detail"], "Recently deleted"),
            (refused["said"]["zh-TW"], "最近刪除"),
        ):
            assert folder_of[-4:] in told and "clerk" in told and way in told

    # The conversation that runs goes on, and so do those that slept, with its own tools.
    assert awake.uses("pour") == "oolong: poured"
    asleep.wakes()
    assert asleep.uses("pour") == "oolong: poured"
    assert asleep.uses("brew") == "oolong: 4 minutes"

    # Somebody has the name by the time it comes back, with its picture and its trial.
    shop.ask("POST", "/studio/creatures", status=201, name="clerk")
    [row] = shop.ask("GET", "/studio/deleted")["items"]
    assert (row["id"], row["title"], row["kind"]) == (
        gone["aside"],
        "clerk",
        "creatures",
    )
    [back] = shop.ask("POST", "/studio/deleted/restore", ids=[row["id"]])["restored"]
    assert (back["name"], back["was"]) == ("clerk-2", "clerk")
    assert "clerk-2" in _names(shop, "creatures")
    shop.name = "clerk-2"
    assert shop.raising()["looks"][""] == face
    assert shop.say("trial", "And now?") == "You are the clerk. (2)"

    # Without another one it is as it was, down to its line in the manifest.
    shop.ask("DELETE", "/studio/creatures/clerk?for_good=true")
    gone = shop.ask("DELETE", "/studio/creatures/clerk-2")
    shop.ask("POST", "/studio/deleted/restore", ids=[gone["aside"]])
    asked = "/configs/creatures/before-start?path="
    shop.ask("GET", f"{asked}{folder}", status=404)
    shop.ask("GET", f"{asked}{folder}-2")
    replaced = {one.replace("clerk-2/", "clerk/") for one in _files(shop.root)}
    assert replaced == {*before} and not shop.ask("GET", "/studio/deleted")["items"]
    listed = yaml.safe_load((shop.root / "kohaku.yaml").read_text("utf-8"))
    assert {"name": "clerk-2", "description": "Knows tea."} in listed["creatures"]


def test_a_team_and_a_part_go_and_come_back_as_they_were(shop):
    before = _files(shop.root)
    clerk = _Talk(shop, shop.root / "creatures" / "clerk")
    team = shop.ask("DELETE", "/studio/teams/crew")
    part = shop.ask("DELETE", "/studio/modules/tools/brew")
    assert part["users"] == {"creatures": ["clerk"], "teams": []}
    assert part["together"] == ["steep"]
    left = {name for name in before if "crew" not in name and "brew" not in name}
    assert {*_files(shop.root)} == left
    assert _names(shop, "creatures")["clerk"] == ["brew"]
    # A conversation from before still has it, and a new one goes without.
    clerk.sleeps()
    clerk.wakes()
    assert clerk.uses("brew") == "oolong: 4 minutes"
    new = _Talk(shop, shop.root / "creatures" / "clerk")
    assert "minutes" not in new.uses("brew")

    ids = [team["aside"], part["aside"]]
    shop.ask("POST", "/studio/deleted/restore", ids=ids)
    after = _files(shop.root)
    manifests = [yaml.safe_load(one.pop("kohaku.yaml")) for one in (before, after)]
    assert after == before and manifests[0] == manifests[1]


def test_it_ends_after_its_days_and_a_conversation_goes_on_without(shop, monkeypatch):
    clerk = _Talk(shop, shop.root / "creatures" / "clerk")
    shop.ask("DELETE", "/studio/creatures/clerk")
    shop.ask("DELETE", "/studio/teams/crew")
    assert len(shop.ask("GET", "/studio/deleted")["items"]) == 2
    later = (datetime.now() + timedelta(days=31)).timestamp()
    sessions = Path(os.environ["KT_SESSION_DIR"])
    with monkeypatch.context() as month_later:
        month_later.setattr("time.time", lambda: later)
        shop.client.portal.call(old_deleted._end_in, shop.client.app.state, sessions)
    assert not shop.ask("GET", "/studio/deleted")["items"]
    assert not list(sessions.parent.glob("studio/**/pour.py"))
    # What it was told is still there, and it says which tool it has no more.
    clerk.sleeps()
    clerk.wakes()
    assert "no tool 'pour'" in clerk.uses("pour")


@pytest.mark.parametrize(
    "of, status",
    [
        ("creatures/ghost", 404),
        ("creatures/.hidden", 400),
        ("teams/ghost", 404),
        ("modules/tools/ghost", 404),
        ("modules/tools/.bad", 400),
        ("modules/no-kind/brew", 400),
        ("teams/%2e%2e", 400),
    ],
)
def test_what_is_not_there_is_not_deleted(shop, of, status):
    before = _files(shop.root.parent)
    shop.ask("DELETE", f"/studio/{of}", status)
    shop.ask("POST", "/studio/deleted/restore", 404, ids=["ghost"])
    assert _files(shop.root.parent) == before


def test_what_an_installed_package_brought_is_not_deleted(shop, tmp_path):
    install_package(str(shop.root), name_override="shop")
    linked = tmp_path / "mine"
    (linked / "creatures" / "cook").mkdir(parents=True)
    (linked / "creatures" / "cook" / "config.yaml").write_text("name: cook\n", "utf-8")
    (linked / "kohaku.yaml").write_text("name: mine\n", "utf-8")
    install_package(str(linked), editable=True)
    shop.ask("POST", "/studio/workspace/open", path="@shop")
    refused = shop.ask("DELETE", "/studio/creatures/clerk", status=409)
    assert refused["detail"]["name"] == "shop"
    assert "clerk" in _names(shop, "creatures")
    # A package that is a folder of the user's own is theirs.
    shop.ask("POST", "/studio/workspace/open", path="@mine")
    shop.ask("DELETE", "/studio/creatures/cook")
    assert not (linked / "creatures" / "cook").exists()
