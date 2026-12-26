"""The MCP servers for every creature, beside those of one."""

import pytest

from kohakuterrarium.core.config.load import build_agent_config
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
