"""A creature that was set up while it ran is kept, alone and with its team, as it was."""

from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.routes.catalog import _deps as catalog_deps

OWN = """\
name: cook
system_prompt: You cook.
input: {type: none}
output: {type: none}
tools: [read, bash, web_fetch, web_search]
subagents: [explore, critic]
plugins: [{name: sandbox, options: {profile: READ_ONLY}}]
triggers: [{type: schedule, name: morning, options: {daily_at: "08:00"}, prompt: Rise.}]
"""


class _Kt:
    def __init__(self, client: TestClient) -> None:
        self.client = client

    def ask(self, method: str, where: str, **body):
        answer = self.client.request(method, f"/api{where}", json=body or None)
        assert answer.status_code < 300, (method, where, answer.text)
        return answer.json()

    def start(self, config: Path) -> tuple[str, str]:
        """The path of a creature that runs from ``config``, and its session."""
        made = self.ask("POST", "/sessions/active/agents", config_path=str(config))
        session = made["session_id"]
        return f"/sessions/{session}/creatures/{made['agent_id']}", session

    def modules(self, creature: str) -> dict[tuple[str, str], tuple]:
        """Whether each module is on, and its options."""
        rows = self.ask("GET", f"{creature}/modules")
        rows = rows["modules"] if isinstance(rows, dict) else rows
        return {
            (one["type"], one["name"]): (one["enabled"], one["options"]) for one in rows
        }

    def wakes(self, creature: str) -> list[tuple]:
        """The times of the creature, each with what it is told then."""
        rows = self.ask("GET", f"{creature}/triggers")
        kept = ("trigger_id", "time", "prompt")
        return [tuple(one[key] for key in kept) for one in rows if one["time"]]

    def tools(self, creature: str) -> tuple[int, int]:
        """How many tools the graph says it has, and how many its settings show as on."""
        session, cid = creature.split("/")[2], creature.rsplit("/", 1)[1]
        [row] = [
            one
            for one in self.ask("GET", f"/sessions/active/{session}")["creatures"]
            if one["creature_id"] == cid
        ]
        rows = self.ask("GET", f"{creature}/modules")
        rows = rows["modules"] if isinstance(rows, dict) else rows
        there = [
            one
            for one in rows
            if one["type"] == "tool" and one["enabled"] and not one["held_back_by"]
        ]
        return row["usable_tools"], len(there)


@pytest.fixture
def kt(tmp_path: Path):
    folder = tmp_path / "home" / "creatures" / "cook"
    folder.mkdir(parents=True)
    (folder / "config.yaml").write_text(OWN, encoding="utf-8")
    with TestClient(create_app()) as client:
        kt = _Kt(client)
        kt.ask("POST", "/studio/workspace/open", path=str(tmp_path / "home"))
        yield kt
    catalog_deps.set_workspace(None)


def test_what_was_switched_and_set_while_it_ran_is_kept(kt, tmp_path):
    """Faults: a tool that was turned off is on again, a limit that was set is gone, and
    what every creature has is written down as if it were chosen for this one."""
    home = tmp_path / "home"
    everyone = "/settings/module-defaults/plugin"
    limit = {"tool_call_budget": {"soft": 8, "hard": 9}}
    kt.ask("PUT", f"{everyone}/budget", values=limit, enabled=True)
    values = {"fallback": "duckduckgo"}
    kt.ask("PUT", "/settings/module-defaults/tool/web_search", values=values)
    creature, session = kt.start(home / "creatures" / "cook")
    # These were not there yet when the creature began.
    values = {"need_content": True}
    kt.ask("PUT", "/settings/module-defaults/tool/web_search", values=values)
    values = {"repeat_failures": 5}
    kt.ask("PUT", f"{everyone}/repeat_guard", values=values, enabled=False)
    kt.ask("PUT", f"{everyone}/gems", values={}, enabled=True)
    fresh = kt.modules(creature)
    assert fresh["plugin", "budget"][0] is True
    before = kt.tools(creature)[0]

    def switch(kind: str, name: str, enabled: bool) -> None:
        path = f"{creature}/modules/{kind}/{name}/toggle"
        kt.ask("POST", path, enabled=enabled)

    for kind, name in (
        ("tool", "bash"),
        ("tool", "group_wire"),
        ("tool", "memory"),
        ("subagent", "critic"),
        ("subagent", "fork"),
        ("plugin", "budget"),
        ("plugin", "sandbox"),
    ):
        switch(kind, name, False)
    asks = not fresh["plugin", "permgate"][0]
    switch("plugin", "permgate", asks)
    switch("plugin", "compact.auto", not fresh["plugin", "compact.auto"][0])
    values = {"turn_budget": {"soft": 2, "hard": 3}, "tool_call_budget": None}
    kt.ask("PUT", f"{creature}/modules/plugin/budget/options", values=values)
    values = {"fallback": "auto"}
    kt.ask("PUT", f"{creature}/modules/tool/web_fetch/options", values=values)
    assert fresh["tool", "web_search"][1]["fallback"] == "duckduckgo"
    values = {"fallback": "none"}
    kt.ask("PUT", f"{creature}/modules/tool/web_search/options", values=values)
    diary = {"name": "diary", "transport": "stdio", "command": "no-such-program"}
    kt.ask("POST", f"{creature}/mcp", servers=[diary])
    switch("mcp", "diary", False)
    kt.ask("DELETE", f"{creature}/triggers/morning")
    kt.ask("POST", f"{creature}/triggers", every_minutes=30, prompt="Stir.")
    now, wakes = kt.modules(creature), kt.wakes(creature)
    assert now != fresh and [one[1:] for one in wakes] == [
        ({"every_minutes": 30}, "Stir.")
    ]
    counted, shown = kt.tools(creature)
    assert counted == shown == before - 3

    cid = creature.rsplit("/", 1)[1]
    raised = f"/studio/raise/sessions/{session}"
    made = kt.ask("POST", f"{raised}/creature", creature_id=cid)
    team = kt.ask("POST", f"{raised}/team", name="kitchen")
    # No config says that a creature has no such tool of a team, so that is told.
    left = {"kind": "tool", "name": "group_wire"}
    assert made["left"] == [left]
    assert team["left"] == [{"creature": "cook", **left}]

    config = home / "creatures" / made["name"] / "config.yaml"
    written = yaml.safe_load(config.read_text(encoding="utf-8"))
    chosen = {
        one if isinstance(one, str) else one["name"]: one for one in written["plugins"]
    }
    assert chosen["budget"] == {
        "name": "budget",
        "enabled": False,
        "options": {"turn_budget": {"soft": 2, "hard": 3}, "tool_call_budget": None},
    }
    # What held there is written down where every new creature gets something else.
    assert chosen["repeat_guard"]["options"] == {"repeat_failures": 3}
    assert chosen["gems"] == {"name": "gems", "enabled": False}
    switched = {"budget", "sandbox", "permgate", "compact.auto"}
    assert chosen.keys() == {*switched, "repeat_guard", "gems"}
    assert written["mcp_servers"] == [{**diary, "enabled": False}]

    # KT's own values stay where every new creature gets others.
    options = {"fallback": "none", "need_content": False}
    assert {"name": "web_search", "options": options} in written["tools"]

    wanted = {**now, ("tool", "group_wire"): fresh["tool", "group_wire"]}
    for gone in (("tool", "bash"), ("tool", "memory")):
        assert wanted.pop(gone)[0] is False
    for gone in (("subagent", "critic"), ("subagent", "fork")):
        assert wanted.pop(gone)[0] is False
    twin, _ = kt.start(config.parent)
    recipe = kt.ask("POST", "/sessions/active/terrariums", config_path=team["path"])
    crew = recipe["terrarium_id"]
    [member] = kt.ask("GET", f"/sessions/active/{crew}")["creatures"]
    again = f"/sessions/{crew}/creatures/{member['creature_id']}"
    for one in (twin, again):
        assert kt.modules(one) == wanted
        assert kt.wakes(one) == wakes
