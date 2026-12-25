"""A team is raised in Studio: one creature becomes one, and one creature again.

The model is played as in ``test_raising.py``: each creature says the first line of its
prompt and how many messages it has read.
"""

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from kohakuterrarium.session.files import newest_sessions, normalize_session_stem
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.graph.manifest import load_manifest
from kohakuterrarium.testing.llm import ScriptEntry
from tests.integration.server.test_raising import (  # noqa: F401
    _answers,
    _Model,
    _Studio,
    studio,
)

OFTEN = {"type": "timer", "options": {"interval": 0.05, "immediate": True}}
TEAMS = "/studio/raise/teams"


@pytest.fixture
def team(studio):  # noqa: F811
    return _Team(studio)


class _Team:
    """What the page of a team does."""

    def __init__(self, page: _Studio) -> None:
        self.page = page
        self.name = ""

    def ask(self, method: str, step: str = "", status: int = 200, **body: Any) -> Any:
        return self.page.ask(method, f"{TEAMS}/{self.name}{step}", status, **body)

    def look(self) -> dict[str, Any]:
        return self.ask("GET")

    def write(self, creature: str, prompt: str) -> None:
        """As an editor outside KT does it."""
        file = self.page.root / "creatures" / creature / "prompts" / "system.md"
        file.write_text(f"{prompt}\n", encoding="utf-8")

    def recipe(self) -> Path:
        return self.page.root / "terrariums" / self.name / "terrarium.yaml"

    def ids(self) -> dict[str, str]:
        return {one["name"]: one["creature_id"] for one in self.look()["members"]}

    def rests(self) -> None:
        self.page.until(lambda: not self.look()["trial"]["busy"])

    def tell(self, member: str, text: str) -> str:
        """Say something to one of them in the trial, and wait for the answer."""
        trial = self.ask("POST", "/open", kind="trial")["trial"]
        side = {**trial, "creature_id": self.ids()[member]}
        base = f"/sessions/{side['session_id']}/creatures/{side['creature_id']}"
        self.page.ask("POST", f"{base}/chat", message=text)
        self.rests()
        return _answers(self.page, side)[-1]


def _made(page: _Studio, name: str, prompt: str, **config: Any) -> None:
    """A creature with that name, by hand."""
    page.name = page.ask("POST", "/studio/raise/creatures", status=201)["name"]
    page.raising("/name", name=name)
    page.name = name
    page.save(prompt, name=name, **config)


def _prompt() -> str:
    """The system prompt of the newest request of a creature on trial."""
    return json.loads(_Model.read_by_trial[-1])[0]["content"]


def _files(folder: Path) -> dict[str, bytes]:
    return {
        file.relative_to(folder).as_posix(): file.read_bytes()
        for file in folder.rglob("*")
        if file.is_file() and ".generations" not in file.parts
    }


def test_a_creature_becomes_a_team_and_one_creature_again(team):
    page = team.page
    timer = OFTEN | {"prompt": "Look at the pond."}
    _made(page, "heron", "You watch.", triggers=[timer])
    heron = page.folder()
    assert page.say("trial", "Hello") == "You watch. (1)"
    alone, before = page.raising(), _files(heron)
    face = alone["looks"][""]
    assert "team" not in alone

    # The keeper makes the team, and tries the new one in it.
    orders = "creatures/orders/prompts/system.md"
    asked = {"message": "How many?", "creature": "orders"}
    _Model.keeper += [
        ScriptEntry(calls=[("add_creature", {"name": "orders", "description": "O"})]),
        ScriptEntry(calls=[("read", {"path": orders})]),
        ScriptEntry(calls=[("write", {"path": orders, "content": "You order.\n"})]),
        ScriptEntry(calls=[("try_creature", asked)]),
        ScriptEntry("There are two."),
    ]
    keeper = page.raising("/open", kind="keeper", grows=True)["keeper"]
    base = f"/sessions/{keeper['session_id']}/creatures/{keeper['creature_id']}"
    page.ask("POST", f"{base}/chat", message="Somebody for the orders too")
    page.until(lambda: "team" in page.raising())
    team.name = page.raising()["team"]
    page.until(lambda: not team.look()["keeper"]["busy"])
    found = team.look()
    assert [one["name"] for one in found["members"]] == ["heron", "orders"]
    assert found["grown_from"] == "heron"
    assert "You order. (1)" in _Model.read_by_keeper[-1]
    assert _answers(page, found["keeper"])[-1] == "There are two."
    # The conversation of the first one went on there, and its files are untouched.
    faces = team.look()["looks"]
    assert faces["heron"] == face != faces["orders"]
    ids = team.ids()
    assert ids["heron"] == alone["trial"]["creature_id"]
    assert found["trial"]["session_id"] == alone["trial"]["session_id"]
    assert team.tell("heron", "And you?").startswith("You watch.")
    assert "Hello" in _Model.read_by_trial[-1]
    assert _files(heron) == before
    # What the page draws of it: nothing has happened since it grew.
    assert found["fresh"]
    drawn = team.ask("GET", "/team")
    both = ["heron", "orders"]
    assert [one["name"] for one in drawn["members"]] == both
    [way] = drawn["channels"]
    assert (way["listens"], way["sends"], drawn["wires"]) == (both, both, [])

    # The keeper changes both and how they talk; each of it is taken back alone, and
    # what the user wrote since stays.
    own, ibis = "prompts/system.md", "creatures/heron/prompts/system.md"
    recipe, first = f"terrariums/{team.name}/terrarium.yaml", "    - name: heron\n"
    wired = f"{first}      output_wiring: [orders]\n"
    _Model.keeper += [
        ScriptEntry(calls=[("read", {"path": orders}), ("read", {"path": ibis})]),
        ScriptEntry(calls=[("write", {"path": orders, "content": "You sell.\n"})]),
        ScriptEntry(calls=[("write", {"path": ibis, "content": "You sing.\n"})]),
        ScriptEntry(calls=[("read", {"path": recipe})]),
        ScriptEntry(calls=[("edit", {"path": recipe, "old": first, "new": wired})]),
        ScriptEntry("Both are another one now."),
    ]
    base = f"/sessions/{keeper['session_id']}/creatures/{keeper['creature_id']}"
    page.ask("POST", f"{base}/chat", message="Change them both")
    page.until(lambda: "You sing" in (heron / own).read_text(encoding="utf-8"))
    page.until(lambda: not team.look()["keeper"]["busy"])
    assert not team.look()["fresh"]
    changed = team.ask("GET", "/before")
    assert changed["members"] == [{"name": n, "change": "changed"} for n in both]
    assert changed["rewired"]
    assert team.ask("GET", "/team")["wires"] == [{"from": "heron", "to": "orders"}]
    team.ask("POST", "/name", name=team.name, description="They sell birds.")
    team.ask("POST", "/restore", talk=True)
    drawn = team.ask("GET", "/team")
    assert (drawn["wires"], drawn["channels"]) == ([], [way])
    assert drawn["description"] == "They sell birds."
    assert not team.ask("GET", "/before")["rewired"]
    was = team.ask("GET", "/before?member=orders")
    assert was["prompts"][own] == "You order.\n"
    step = f"/generations/now/changes?since={was['generation']}&member=orders"
    assert team.ask("GET", step)["now"]["prompts"] == {own: "You sell.\n"}
    team.ask("POST", "/restore", files=[own], member="orders")
    assert (page.root / orders).read_text(encoding="utf-8") == "You order.\n"
    assert (heron / own).read_text(encoding="utf-8") == "You sing.\n"
    team.ask("POST", "/restore", files=[own], member="heron")
    assert _files(heron) == before

    # A changed file reaches the one it belongs to; the other keeps the prompt it sent.
    sent = _prompt()
    team.write("orders", "You count.")
    assert team.tell("orders", "Again?").startswith("You count.")
    assert "How many?" in _Model.read_by_trial[-1]
    team.tell("heron", "Still there?")
    assert _prompt() == sent

    # One that cannot be loaded leaves the team as it was, and says why.
    config = page.root / "creatures/orders/config.yaml"
    good = config.read_text(encoding="utf-8")
    config.write_text("name: [", encoding="utf-8")
    assert "orders" in team.look()["trial"]["fault"]
    config.write_text(good, encoding="utf-8")
    assert team.look()["trial"]["fault"] == ""

    # No clock woke anybody in all that time; a press does, and only the one meant.
    assert not [one for one in _Model.told if "pond" in one]
    [due] = team.look()["trial"]["wakes"]
    assert due["creature"] == "heron"
    team.ask("POST", "/wake", trigger=due["id"], creature="heron")
    page.until(lambda: any("pond" in one for one in _Model.told))
    team.rests()

    # One of them goes back alone, and two generations of the team answer side by side.
    team.write("heron", "You wait.")
    kept = team.ask("GET", "/generations")["generations"]
    team.ask("POST", f"/generations/{kept[-1]['id']}?member=orders")
    system = page.root / orders
    assert system.read_text(encoding="utf-8") == "You order.\n"
    assert (heron / "prompts/system.md").read_text(encoding="utf-8") == "You wait.\n"
    team.ask("POST", "/compare", left=kept[-1]["id"], right="")
    team.ask("POST", "/compare/say", messages=["What do you do?"])
    sides = team.look()["compared"]["sides"]
    page.until(lambda: all(_answers(page, side) for side in sides))
    said = [_answers(page, side)[0] for side in sides]
    assert said == ["You watch. (1)", "You wait. (1)"]
    team.ask("DELETE", "/compare")

    # A new name is only a name.
    team.ask("POST", "/members/orders/name", name="shop")
    assert not system.exists()
    assert team.tell("shop", "And now?").startswith("You order.")
    assert team.ids() == {"heron": ids["heron"], "shop": ids["orders"]}
    assert team.look()["looks"] == {"heron": face, "shop": faces["orders"]}
    assert "How many?" in _Model.read_by_trial[-1]

    # One creature again: what it was, with all that was said, and the other's files stay.
    back = team.ask("POST", "/back-to-one")
    assert (back["of"], back["name"]) == ("creatures", "heron")
    assert team.look() == {"became": "heron"}
    assert _files(heron) == before
    assert (page.root / "creatures/shop/config.yaml").is_file()
    assert page.say("trial", "Alone?").startswith("You watch.")
    assert all(one in _Model.read_by_trial[-1] for one in ("Hello", "Still there?"))
    assert page.raising()["trial"]["creature_id"] == ids["heron"]
    assert page.raising()["looks"] == {"": face}


def _graph(file: Path) -> dict[str, Any]:
    """What a saved session says of its team, with names in place of ids."""
    store = SessionStore.open_readonly(file, snapshot=True)
    try:
        saved, meta = load_manifest(store), store.load_meta()
    finally:
        store.close(update_status=False)
    names = {one.creature_id: one.display_name or one.name for one in saved.creatures}
    configs = {
        names[one.creature_id]: {
            **{k: v for k, v in one.config_snapshot.items() if k != "name"},
            "privileged": one.is_privileged,
            "generation": one.generation,
            "parent": names.get(one.parent_creature_id),
        }
        for one in saved.creatures
    }
    told = ("config_type", "terrarium_name", "terrarium_channels")
    return {
        "configs": configs,
        "channels": sorted((c.name, c.description, c.direct) for c in saved.channels),
        "listen": sorted((names[cid], name) for cid, name in saved.listen),
        "send": sorted((names[cid], name) for cid, name in saved.send),
        "meta": {key: meta.get(key) for key in (*told, "terrarium_creatures")},
    }


def test_a_team_that_took_its_files_again_is_the_one_they_start(team):
    """What the running team is made of drifts from the recipe otherwise."""
    page = team.page
    for name in ("heron", "crab", "snail"):
        _made(page, name, f"You are the {name}.")
    team.name = "pond"

    def member(name: str, **more: Any) -> dict[str, Any]:
        both = {"listen": ["water"], "can_send": ["water"]}
        base = f"../../creatures/{name}"
        return {"name": name, "base_config": base, "channels": both, **more}

    def write(*creatures: dict[str, Any], **channels: Any) -> None:
        recipe = {"name": "pond", "creatures": creatures, "channels": channels}
        team.recipe().parent.mkdir(parents=True, exist_ok=True)
        body = {"terrarium": json.loads(json.dumps(recipe))}
        team.recipe().write_text(yaml.safe_dump(body), encoding="utf-8")

    def ended() -> Path:
        """The file of the trial, once its conversation is over."""
        team.tell("heron", "Hello")
        [row] = [
            one for one in team.ask("GET", "/trials")["trials"] if one["now"] is True
        ]
        team.ask("POST", "/start-over", kind="trial")
        files = {normalize_session_stem(one): one for one in newest_sessions(page.kept)}
        return files[row["session"]]

    write(member("heron", privileged=True), member("crab"), water={"description": "W"})
    team.tell("crab", "Who are you?")
    # Another one, below the first; who was there is gone, and there is a channel more.
    write(
        member("heron", privileged=True),
        member("snail", parent="heron", output_wiring=["heron"]),
        water={"description": "Deep"},
        shore={"description": "S"},
    )
    assert team.tell("snail", "Who are you?").startswith("You are the snail.")
    taken = ended()
    assert _graph(taken) == _graph(ended())


def test_ended_trials_stay_with_the_creature_that_had_them(studio):  # noqa: F811
    """Another creature may get the name that a renamed one had."""
    _made(studio, "heron", "You watch.")
    studio.say("trial", "Hello")
    studio.raising("/start-over", kind="trial")
    studio.raising("/name", name="egret")
    _made(studio, "heron", "You wait.")

    def trials(name: str) -> list[dict[str, Any]]:
        return studio.ask("GET", f"/studio/raise/creatures/{name}/trials")["trials"]

    assert trials("heron") == []
    [ended] = trials("egret")
    studio.say("trial", "Hello")
    assert [one["now"] for one in trials("heron")] == [True]
    rows = studio.ask("GET", "/sessions?refresh=true&studio=true")["sessions"]
    whose = {row["name"]: row["studio"]["creature"] for row in rows}
    assert whose.pop(ended["session"]) == "egret"
    assert set(whose.values()) == {"heron"}


def test_the_session_of_a_team_has_the_faces_it_has_in_studio(team):
    """Two of the same creature differ, and the first of them has the one it has alone."""
    page = team.page
    _made(page, "heron", "You watch.")
    face = page.raising()["looks"][""]
    team.name = "pond"
    twice = [
        {"name": name, "base_config": "../../creatures/heron"}
        for name in ("one", "two")
    ]
    team.recipe().parent.mkdir(parents=True)
    body = {"terrarium": {"name": "pond", "creatures": twice}}
    team.recipe().write_text(yaml.safe_dump(body), encoding="utf-8")
    faces = team.look()["looks"]
    assert faces["one"] == face != faces["two"]
    where = {"config_path": str(team.recipe().parent), "pwd": str(page.root)}
    for _ in range(2):
        begun = page.ask("POST", "/sessions/active/terrarium", **where)
        assert {one["name"]: one["look"] for one in begun["creatures"]} == faces

    # One that is picked for the second is that of its place, and the creature keeps its own.
    [second] = [one for one in begun["creatures"] if one["name"] == "two"]
    at = (
        f"/sessions/active/{begun['session_id']}/creatures/{second['creature_id']}/look"
    )
    page.ask("POST", at, look="shell")
    assert team.look()["looks"] == {"one": face, "two": "shell"}
    assert page.ask("GET", "/studio/raise/faces")["heron"] == face


def test_creatures_with_the_same_face_keep_it_in_a_team(team):
    page = team.page
    for name in ("heron", "otter"):
        _made(page, name, "You watch.", look="shell")
        assert page.raising()["looks"][""] == "shell"
    team.name = "pond"
    both = [
        {"name": name, "base_config": f"../../creatures/{name}"}
        for name in ("heron", "otter")
    ]
    team.recipe().parent.mkdir(parents=True)
    body = {"terrarium": {"name": "pond", "creatures": both}}
    team.recipe().write_text(yaml.safe_dump(body), encoding="utf-8")
    assert team.look()["looks"] == {"heron": "shell", "otter": "shell"}
