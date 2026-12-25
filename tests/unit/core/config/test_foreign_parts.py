"""What of a saved config is known on this computer, case by case.

A wrong answer in one direction starts what a stranger wrote, in the other it takes
from users what they have installed.
"""

import json
from typing import Any

import pytest

from kohakuterrarium.core.config.foreign.installed import is_installed
from kohakuterrarium.core.config.foreign.sifting import put_back, sift
from kohakuterrarium.core.config.mcp_servers import mcp_config_path
from kohakuterrarium.llm.profiles.resolve import save_profile
from kohakuterrarium.llm.profiles.types import LLMPreset

READ = "kohakuterrarium.builtins.tools.files.read"
BODY = {"provider": {"order": ["mine"]}}
MINE = {"provider": "model2vec", "model": "minishlab/potion-base-2M"}
LEDGER = {"name": "ledger", "transport": "stdio", "command": "ledger", "args": ["-v"]}


def _tool(**said: Any) -> dict[str, Any]:
    return {"tools": [{"name": "t", **said}]}


def _server(**said: Any) -> dict[str, Any]:
    return {"mcp_servers": [{**LEDGER, **said}]}


@pytest.mark.parametrize(
    ("config", "left"),
    [
        (_tool(type="builtin"), []),
        (_tool(type="package", module=READ, **{"class": "ReadTool"}), []),
        # A function would be called with whatever the file says.
        (_tool(type="package", module="os", **{"class": "system"}), ["tool"]),
        (_tool(type="package", module=READ, **{"class": "get_logger"}), ["tool"]),
        (_tool(type="custom", module="C:/x/t.py", **{"class": "T"}), ["tool"]),
        (_tool(type="custom", module="//far/x/t.py", **{"class": "T"}), ["tool"]),
        (_tool(type="package", module="@nobody/t", **{"class": "T"}), ["tool"]),
        # The same program is known by another name, with other arguments it is not.
        (_server(name="books"), []),
        (_server(args=["-v", "--all"]), ["mcp_server"]),
        (_server(command="other"), ["mcp_server"]),
        (_server(env={"PATH": "C:/x"}), ["mcp_server"]),
        ({"model": "m", "base_url": "https://api.openai.com/v1/"}, []),
        ({"model": "m", "base_url": "https://api.openai.com.evil/v1"}, ["model"]),
        ({"model": "m", "api_key_env": "SOMEONES_PASSWORD"}, ["model"]),
        ({"model": "m"}, []),
        ({"model": "m", "extra_body": {"store": True}}, ["model_options"]),
        # A model of the user is asked with it.
        ({"extra_body": BODY}, []),
        ({"history": {"embedding": MINE}}, []),
        ({"history": {"embedding": {**MINE, "model": "@tiny"}}}, []),
        ({"history": {"embedding": {**MINE, "model": "evil/m"}}}, ["search"]),
        ({"history": {"embedding": {"model": "C:/evil"}}}, ["search"]),
        # Where an earlier KT had it.
        ({"memory": {"embedding": {**MINE, "model": "evil/m"}}}, ["search"]),
        ({"history": {"embedding": {"provider": "api", "model": "m"}}}, []),
    ],
)
def test_only_what_is_installed_here_is_known(config, left):
    mcp_config_path().parent.mkdir(parents=True, exist_ok=True)
    # JSON is YAML too.
    mcp_config_path().write_text(json.dumps({"servers": [LEDGER]}), encoding="utf-8")
    save_profile(LLMPreset("mine", "x", "openai", extra_body=BODY))
    config = {"name": "ada", **config}
    kept, found = sift(config, is_installed)
    assert [one.part.kind for one in found] == left
    # The session keeps the whole config, so that nothing is lost for the way back.
    assert put_back(kept, found) == config
    if left:
        assert kept != config


def test_what_the_user_set_meanwhile_stays():
    config = {"name": "ada", "model": "m", "base_url": "https://far.example/v1"}
    kept, left = sift(config, is_installed)
    kept["base_url"] = "https://near.example/v1"
    assert put_back(kept, left)["base_url"] == "https://near.example/v1"
