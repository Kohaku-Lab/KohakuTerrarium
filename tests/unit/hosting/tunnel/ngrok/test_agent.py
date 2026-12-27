import json

import pytest

from kohakuterrarium.hosting.tunnel.ngrok.agent import (
    NgrokReader,
    ngrok_command,
    ngrok_config,
)


def _line(**entry):
    return json.dumps({"lvl": "info", **entry})


def test_the_log_gives_address_connections_and_errors():
    reader = NgrokReader("")
    assert not reader.read("not json") and not reader.read("[1]")
    assert reader.read(_line(msg="client session established")) and not reader.address
    assert not reader.read(_line(msg="started tunnel", url="http://plain.example"))
    assert reader.read(_line(msg="started tunnel", url="https://a.ngrok-free.dev"))
    assert reader.address == "https://a.ngrok-free.dev"
    for message in (
        "session closed, starting reconnect loop",
        "failed to reconnect session",
    ):
        assert reader.read(_line(lvl="error", msg=message, obj="csess")) is False
    assert reader.read(_line(msg="client session established"))
    visitor = _line(msg="join connections", url="https://visitor.example")
    assert reader.read(visitor) is None
    assert reader.address == "https://a.ngrok-free.dev"
    assert reader.problem().reason == "tunnel_failed"
    reader.read(_line(msg="failed", err="limit\nERR_NGROK_725"))
    assert (reader.problem().reason, reader.problem().shown) == (
        "ngrok_refused",
        "ERR_NGROK_725",
    )


@pytest.mark.parametrize("is_known", [True, False])
def test_a_key_in_a_message_is_left_out(is_known):
    key = "2abcDEF" * 6
    reader = NgrokReader(key if is_known else "")
    reader.read(_line(msg="failed", err=f"Your authtoken: {key}\nERR_NGROK_105"))
    assert reader.problem().reason == "key_refused"
    assert key not in str(reader.problem()) and "Your" in str(reader.problem())


def test_the_key_stays_out_of_the_command_and_ngroks_local_page_off(tmp_path):
    command = ngrok_command("ngrok", 8123, tmp_path / "agent.yml", "")
    assert command[:3] == ["ngrok", "http", "http://127.0.0.1:8123"]
    assert "--url" not in command
    agent = ngrok_config("key")["agent"]
    assert agent["web_addr"] is False and agent["remote_management"] is False
