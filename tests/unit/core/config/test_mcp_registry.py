"""The MCP servers for every creature, beside those of one."""

import json

import pytest

from kohakuterrarium.core.config.creature_servers import servers_of
from kohakuterrarium.core.config.load import build_agent_config
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.config.mcp_servers import mcp_config_path


def _servers(tmp_path, shared, *own):
    mcp_config_path().parent.mkdir(parents=True, exist_ok=True)
    mcp_config_path().write_text(shared, encoding="utf-8")
    config = build_agent_config({"name": "x", "mcp_servers": list(own)}, tmp_path)
    return [(server["name"], server["url"]) for server in config.mcp_servers]


def test_a_server_of_the_creature_goes_before_the_shared_one_of_its_name(tmp_path):
    shared = "- {name: a, url: 'http://all'}\n- {name: b, url: 'http://all'}\n"
    own = [{"name": "a", "url": "http://own"}, {"name": "c", "url": "http://own"}]
    assert _servers(tmp_path, shared, *own) == [
        ("a", "http://own"),
        ("b", "http://all"),
        ("c", "http://own"),
    ]


@pytest.mark.parametrize("broken", ["name: not-a-list\n", "- name: [unclosed\n"])
def test_a_broken_file_of_shared_servers_stops_no_creature(tmp_path, broken):
    own = {"name": "c", "url": "http://own"}
    assert _servers(tmp_path, broken, own) == [("c", "http://own")]


A_OFF, A_ON = {"name": "a", "enabled": False}, {"name": "a", "enabled": True}
A_OWN = {"name": "a", "url": "http://own"}


@pytest.mark.parametrize(
    "shared, base, own, expected",
    [
        ("", [], [A_OFF], ("http://all", "everyone", False)),
        ("enabled: false", [], [], ("http://all", "everyone", False)),
        ("enabled: false", [], [A_ON], ("http://all", "everyone", True)),
        ("", [A_OWN], [A_OFF], ("http://own", "config", False)),
        ("", [A_OFF], [A_ON], ("http://all", "everyone", True)),
        ("", [], [{**A_OWN, "disabled": True}], ("http://own", "config", False)),
        ("", [], {"a": {"enabled": False}}, ("http://all", "everyone", False)),
    ],
)
def test_a_creature_turns_a_server_off_or_on_that_another_place_describes(
    tmp_path, shared, base, own, expected
):
    mcp_config_path().parent.mkdir(parents=True, exist_ok=True)
    line = ", ".join(filter(None, ["name: a", "url: 'http://all'", shared]))
    mcp_config_path().write_text(f"- {{{line}}}\n", encoding="utf-8")
    below = tmp_path / "base"
    below.mkdir()
    said = json.dumps({"name": "below", "mcp_servers": base})
    (below / "config.yaml").write_text(said, encoding="utf-8")
    config = build_agent_config(
        {"name": "x", "base_config": str(below), "mcp_servers": own}, tmp_path
    )
    [one] = servers_of(config).values()
    assert (one.entry["url"], one.source, one.enabled) == expected


ORDER = ("everyone", "config", "project", "session", "creature")
FULL = {"name": "a", "url": "http://own"}


@pytest.mark.parametrize(
    "places, expected",
    [({one: FULL for one in ORDER[: n + 1]}, (ORDER[n], True)) for n in range(5)]
    + [({"everyone": FULL, one: A_OFF}, ("everyone", False)) for one in ORDER[1:]]
    + [
        ({"config": FULL, "project": A_OFF}, ("config", False)),
        ({"everyone": FULL, "config": A_OFF, "project": A_ON}, ("everyone", True)),
        ({"everyone": FULL, "project": A_OFF, "session": A_ON}, ("everyone", True)),
        ({"everyone": FULL, "config": A_ON, "project": A_OFF}, ("everyone", False)),
        ({"project": A_OFF, "session": FULL}, ("session", True)),
        ({"project": {**FULL, **A_OFF}, "creature": A_ON}, ("project", True)),
    ],
)
def test_the_nearer_place_counts_for_a_name_also_when_it_says_off(places, expected):
    listed = [places[one] for one in ("config",) if one in places]
    listed += [
        {**places[one], "added_here": one}
        for one in ("creature", "session")
        if one in places
    ]
    shared = [
        {**places[one], "cwd": "of-all"} for one in ("everyone",) if one in places
    ]
    config = AgentConfig(name="x", mcp_servers=listed, mcp_registry=shared)
    project = [places[one] for one in ("project",) if one in places]
    [one] = servers_of(config, project=project).values()
    assert (one.source, one.enabled) == expected
