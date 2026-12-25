"""``kt config attention`` and ``GET`` / ``PUT /api/settings/attention``: one setting."""

import argparse

from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.routes.identity.rules.attention import router
from kohakuterrarium.cli.config.config import config_cli
from kohakuterrarium.cli.parser.config import add_config_subparser
from kohakuterrarium.core.config.attention import AttentionRule
from kohakuterrarium.terrarium.attention.settings import load_settings

URL = "/api/settings/attention"


def _run(*words: str) -> int:
    parser = argparse.ArgumentParser()
    add_config_subparser(parser.add_subparsers())
    return config_cli(parser.parse_args(["config", "attention", *words]))


def test_the_command_and_the_page_change_the_same_rule(capsys):
    app = FastAPI()
    app.include_router(router, prefix="/api/settings")
    client = TestClient(app)
    whole = client.get(URL).json()
    assert AttentionRule(**whole) == AttentionRule()
    assert _run("set", "messages", "4") == 0
    assert client.put(URL, json={"mode": "named"}).json() == {
        **whole,
        "messages": 4,
        "mode": "named",
    }
    capsys.readouterr()
    assert _run() == 0
    shown = capsys.readouterr().out.splitlines()
    assert "mode: named" in shown and "messages: 4" in shown
    assert _run("set", "messages", "default") == 0
    assert load_settings() == AttentionRule(mode="named")
    # What means nothing is said and not stored.
    assert _run("set", "messages", "many") == 1
    assert "attention.messages must be" in capsys.readouterr().out
    refused = client.put(URL, json={"quiet_seconds": -1})
    assert refused.status_code == 400
    assert "attention.quiet_seconds" in refused.json()["detail"]
    assert load_settings() == AttentionRule(mode="named")
