"""A server shown in the fields of a form and saved from them again."""

import pytest

from kohakuterrarium.studio.identity.mcp.form import fields_of, server_from

PROGRAM = {
    "name": "files",
    "transport": "stdio",
    "command": "C:\\Program Files\\node\\npx.cmd",
    "args": ["-y", "files-mcp", "D:\\my files"],
    "env": {"TOKEN": "a=b c", "EMPTY": ""},
    "url": "",
    "headers": {},
    "cwd": "D:\\work here",
    "connect_timeout": 40.0,
}
ADDRESS = {
    "name": "remote",
    "transport": "streamable_http",
    "command": "",
    "args": [],
    "env": {},
    "url": "https://h/mcp",
    "headers": {"Authorization": "Bearer a b", "X-Up": "http://x:1"},
    "cwd": "",
    "connect_timeout": None,
}


@pytest.mark.parametrize("server", [PROGRAM, ADDRESS], ids=["program", "address"])
def test_a_form_that_is_saved_unchanged_changes_nothing(server):
    assert server_from(fields_of(server)) == server


def test_a_variable_without_a_value_is_no_server():
    with pytest.raises(ValueError, match="TOKEN"):
        server_from({**fields_of(PROGRAM), "env": "TOKEN"})
