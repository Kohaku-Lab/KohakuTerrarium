"""Unit tests for ``laboratory/node/settings.py``, its command and its route."""

import argparse
import sys

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.routes.identity.node import router
from kohakuterrarium.cli.config.config import config_cli
from kohakuterrarium.cli.parser.config import add_config_subparser
from kohakuterrarium.laboratory.node import settings


@pytest.fixture(autouse=True)
def _config(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.delenv(settings.VARIABLE, raising=False)


def test_the_environment_goes_before_the_file_and_android_before_both(monkeypatch):
    assert not settings.runs_separate()
    settings.save_settings({"process": "separate"})
    assert settings.runs_separate()
    monkeypatch.setenv(settings.VARIABLE, "same")
    assert not settings.runs_separate()
    monkeypatch.setenv(settings.VARIABLE, "separate")
    monkeypatch.setattr(sys, "getandroidapilevel", lambda: 34, raising=False)
    assert not settings.runs_separate()


def test_a_broken_file_reads_as_the_default(tmp_path):
    for text in ("{", '{"process": "elsewhere"}', "[]"):
        (tmp_path / "node.json").write_text(text, "utf-8")
        assert settings.load_settings() == settings.NodeSettings()


def test_the_command_and_the_route_store_the_same_setting(capsys):
    parser = argparse.ArgumentParser()
    add_config_subparser(parser.add_subparsers())
    asked = parser.parse_args(["config", "node", "set", "process", "separate"])
    assert config_cli(asked) == 0
    assert "process: separate" in capsys.readouterr().out

    app = FastAPI()
    app.include_router(router, prefix="/api/settings")
    app.dependency_overrides[verify_admin_token] = lambda: None
    with TestClient(app) as client:
        assert client.get("/api/settings/node").json() == {
            "process": "separate",
            "can_separate": True,
            "from_environment": None,
        }
        bad = client.put("/api/settings/node", json={"process": "elsewhere"})
        assert bad.status_code == 400 and "separate" in bad.json()["detail"]
        saved = client.put("/api/settings/node", json={"process": None})
        assert saved.json()["process"] == "same"
    assert settings.load_settings().process == "same"
