"""The saved list of MCP servers, and the answers that become one."""

import pytest

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.studio.identity.mcp.servers import (
    delete_server,
    load_servers,
    mcp_config_path,
    prompt_server_dict,
    save_servers,
    upsert_server,
)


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


def test_enter_at_every_question_keeps_the_server_as_it_is():
    server = {
        "name": "notes",
        "transport": "stdio",
        "command": "notes",
        "args": ["--port", "3"],
        "env": {"KEY": "a"},
        "url": "",
        "headers": {"X-Key": "b"},
        "connect_timeout": 2.5,
        "cwd": "/work/notes",
    }
    assert prompt_server_dict(server, lambda _asked, default: default) == server


@pytest.mark.parametrize(
    "label, answer, words",
    [
        ("Args JSON array", "{not json", "Invalid args JSON"),
        ("Args JSON array", '{"a":1}', "Args must be"),
        ("Env JSON object", "{not json", "Invalid env JSON"),
        ("Env JSON object", "[1,2]", "Env must be"),
        ("Headers JSON object", "{not json", "Invalid headers JSON"),
        ("Headers JSON object", "[1,2]", "Headers must be"),
        ("Name", "", "Name is required"),
        ("Connect timeout (seconds)", "abc", "Invalid connect timeout"),
    ],
)
def test_an_answer_that_cannot_be_used_is_named(label, answer, words):
    answers = {"Name": "x", label: answer}
    with pytest.raises(ValueError, match=words):
        prompt_server_dict(None, lambda asked, default: answers.get(asked, default))
