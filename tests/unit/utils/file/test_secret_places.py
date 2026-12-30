"""What KT writes of keys, tokens and logins lies where ``SECRET_PLACES`` says it does."""

import os

import pytest

from kohakuterrarium.api.auth.config_write import write_auth_section
from kohakuterrarium.api.push.keys import PushKeys
from kohakuterrarium.cli.serve.serve import state_path
from kohakuterrarium.hosting.at_login.server import order_path
from kohakuterrarium.hosting.at_login.worker import LoginStart
from kohakuterrarium.laboratory.host_token import save_host_token
from kohakuterrarium.laboratory.pairing.joined import Joined, JoinedFile
from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.mcp_server.endpoint import EndpointStore
from kohakuterrarium.session.own.seals import FILE, look_first
from kohakuterrarium.studio.identity.mcp.servers import save_servers
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.atomic import read_json
from kohakuterrarium.utils.file.private import SECRET_PLACES

SECRET = "canary-5f1d2c"


def _write_everything(home) -> set[str]:
    """Have each part of KT keep a secret; returns those that KT made up itself."""
    save_api_key("openai", SECRET)
    CodexTokens(access_token=SECRET, refresh_token=SECRET).save()
    save_servers([{"name": "files", "command": "x", "env": {"TOKEN": SECRET}}])
    write_auth_section({"host_token": SECRET})
    save_host_token(SECRET)
    pairing = JoinedFile(home)
    for number in "12":
        pairing.write(Joined(number, "http://127.0.0.1:1", "desk", "public", SECRET))
    LoginStart(home).keep_settings({"host_token": SECRET})
    look_first()
    endpoint = EndpointStore(home).configure(tunnel="cloudflare_quick")
    push = PushKeys(home / "push" / "key.json")
    return {push.private(), endpoint.secret, read_json(home / FILE)["key"]}


def test_every_secret_lies_in_a_listed_place():
    home = config_dir()
    secrets = {SECRET, *_write_everything(home)}
    listed = [home / place for place in SECRET_PLACES]

    holding = {
        file
        for file in home.rglob("*")
        if file.is_file() and any(one.encode() in file.read_bytes() for one in secrets)
    }

    assert len(holding) >= 10
    assert [f for f in holding if not any(f.is_relative_to(p) for p in listed)] == []
    # The options of a server may hold the token of its machines.
    assert {state_path(), order_path()} <= set(listed)


@pytest.mark.skipif(os.name == "nt", reason="Windows keeps the rules of the folder")
def test_a_listed_file_is_readable_by_its_owner_only():
    home = config_dir()
    _write_everything(home)
    files = [home / place for place in SECRET_PLACES if (home / place).is_file()]
    assert len(files) >= 8
    assert [f.name for f in files if f.stat().st_mode & 0o077] == []
