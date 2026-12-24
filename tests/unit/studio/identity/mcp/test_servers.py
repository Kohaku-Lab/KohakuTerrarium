"""MCP servers: the saved list, what the prompts make of the answers, and a creature's."""

import pytest

from kohakuterrarium.errors import ConfigError, MCPConfigError
from kohakuterrarium.studio.identity.mcp.servers import (
    TRANSPORT_LABEL,
    delete_server,
    find_server,
    load_agent_mcp_servers,
    load_servers,
    mcp_config_path,
    prompt_server_dict,
    save_servers,
    upsert_server,
)


def test_a_server_is_kept_once_under_its_name():
    upsert_server({"name": "alpha", "transport": "stdio"})
    upsert_server({"name": "beta"})
    upsert_server({"name": "alpha", "transport": "http"})
    assert sorted(s["name"] for s in load_servers()) == ["alpha", "beta"]
    assert find_server("alpha")["transport"] == "http"
    assert [delete_server("alpha"), delete_server("alpha")] == [True, False]
    assert find_server("alpha") is None
    with pytest.raises(ValueError, match="Name is required"):
        upsert_server({})


@pytest.mark.parametrize("text", ["not_a_list: true", "not: : yaml: :"])
def test_a_broken_list_is_no_server(text):
    mcp_config_path().write_text(text)
    assert load_servers() == []
    for change in (
        lambda: upsert_server({"name": "alpha"}),
        lambda: delete_server("alpha"),
        lambda: save_servers([]),
    ):
        with pytest.raises(ConfigError, match="mcp_servers.yaml"):
            change()
    assert mcp_config_path().read_text() == text, "it is not written over"


def _ask(existing=None, **answers):
    """The server of these answers; Enter for every other question."""
    asked = []
    labels = {
        "transport": TRANSPORT_LABEL,
        "args": "Args JSON array",
        "env": "Env JSON object",
        "headers": "Headers JSON object",
        "timeout": "Connect timeout (seconds)",
        "name": "Name",
    }
    given = {labels[key]: value for key, value in answers.items()}

    def prompt(label, default):
        asked.append(label)
        return given.get(label, default)

    try:
        return prompt_server_dict(existing, prompt)
    except ValueError as error:
        error.asked = asked
        raise


def test_the_answers_become_a_server():
    made = _ask(
        name="alpha",
        transport="Streamable-HTTP",
        args='["a","b"]',
        env='{"K":"V"}',
        headers='{"Authorization":"Bearer t"}',
        timeout="5.5",
    )
    expected = {
        "name": "alpha",
        "transport": "streamable_http",
        "args": ["a", "b"],
        "env": {"K": "V"},
        "headers": {"Authorization": "Bearer t"},
        "connect_timeout": 5.5,
    }
    assert {key: made[key] for key in expected} == expected
    # Enter at every question keeps the server as it is, also an older transport.
    old = {**expected, "transport": "http"}
    assert {key: _ask(old)[key] for key in old} == old
    assert _ask(name="x", timeout="")["connect_timeout"] is None


@pytest.mark.parametrize(
    "answers, words",
    [
        ({"args": "{not json"}, "Invalid args JSON"),
        ({"args": '{"a":1}'}, "Args must be"),
        ({"env": "{not json"}, "Invalid env JSON"),
        ({"env": "[1,2]"}, "Env must be"),
        ({"headers": "{not json"}, "Invalid headers JSON"),
        ({"headers": "[1,2]"}, "Headers must be"),
        ({"name": ""}, "Name is required"),
        ({"timeout": "abc"}, "Invalid connect timeout"),
    ],
)
def test_an_answer_that_cannot_be_used_is_named(answers, words):
    with pytest.raises(ValueError, match=words):
        _ask(**{"name": "x", **answers})


def test_an_unknown_transport_is_told_before_the_next_question():
    with pytest.raises(MCPConfigError, match="choose one of: stdio") as refused:
        _ask(name="x", transport="websocket")
    assert refused.value.asked == ["Name", TRANSPORT_LABEL]


@pytest.mark.parametrize(
    "name, text, servers, problem",
    [
        ("config.yaml", "mcp_servers: [{name: s1}]", [{"name": "s1"}], ""),
        ("config.yml", "mcp_servers: []", [], ""),
        ("config.yaml", ":\n:not yaml:", [], "config.yaml"),
        ("other.txt", "", [], "No config.yaml"),
    ],
)
def test_the_servers_of_a_creature(tmp_path, name, text, servers, problem):
    (tmp_path / name).write_text(text)
    found, config, error = load_agent_mcp_servers(str(tmp_path))
    assert found == servers
    assert bool(error) == bool(problem)
    if not problem:
        assert config.name == name


def test_a_creature_that_is_not_there():
    found, config, error = load_agent_mcp_servers("/no/such/path")
    assert (found, config) == ([], None) and "/no/such/path" in error
