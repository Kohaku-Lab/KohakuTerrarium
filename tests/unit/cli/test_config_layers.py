"""What a server or a worker starts with: defaults < YAML < environment < options."""

import argparse

import pytest

from kohakuterrarium.cli.serve import config_layers
from kohakuterrarium.cli.serve.config_layers import (
    apply_cli_to_overrides,
    load_layered_config,
)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for key in """KT_HTTP_HOST KT_HTTP_PORT KT_LAB_BIND KT_LAB_TOKEN KT_HOST_TOKEN
        KT_HOST_URL KT_CLIENT_NAME KT_CONFIG_FILE KT_LOG_LEVEL KT_SESSION_DIR
        KT_HEARTBEAT_INTERVAL KT_AUTO_RESUME""".split():
        monkeypatch.delenv(key, raising=False)


def test_what_nobody_set(monkeypatch):
    host = load_layered_config("host")
    # Only this computer reaches a server nobody opened.
    assert host["http"] == {"host": "127.0.0.1", "port": 8001}
    assert host["lab"]["bind"] == "127.0.0.1:8100" and host["auto_resume"] is True
    assert load_layered_config("client")["host_url"] == ""
    whole = load_layered_config("all")
    # The page opens on purpose only; the port of the workers has a token.
    assert whole["http"]["host"] == "127.0.0.1"
    assert whole["lab"]["bind"] == "0.0.0.0:8100"
    with pytest.raises(ValueError, match="unknown config role"):
        load_layered_config("worker-deluxe")


def test_each_layer_wins_over_the_one_before(tmp_path, monkeypatch):
    file = tmp_path / "host.yaml"
    file.write_text("http: {port: 9000}\nauto_resume: false\n", encoding="utf-8")
    monkeypatch.setenv("KT_CONFIG_FILE", str(file))
    config = load_layered_config("host")
    assert config["http"] == {"host": "127.0.0.1", "port": 9000}
    assert config["auto_resume"] is False
    monkeypatch.setenv("KT_HTTP_PORT", "9001")
    monkeypatch.setenv("KT_AUTO_RESUME", "1")
    config = load_layered_config("host")
    assert config["http"]["port"] == 9001 and config["auto_resume"] is True

    # An option that was not given leaves the layers below alone.
    given = argparse.Namespace(port=0, host="::1")
    options = apply_cli_to_overrides(
        given, {"port": ("http", "port"), "host": ("http", "host")}
    )
    assert load_layered_config("host", options)["http"] == {"host": "::1", "port": 9001}

    file.write_text(":\n: -", encoding="utf-8")
    with pytest.raises(ValueError, match="invalid YAML"):
        load_layered_config("host")


@pytest.mark.parametrize("wrong", ["nan", "inf", "0", "-3", "often"])
def test_a_heartbeat_that_means_nothing_is_as_if_not_set(
    tmp_path, monkeypatch, caplog, wrong
):
    monkeypatch.setenv("KT_CONFIG_FILE", str(tmp_path / "client.yaml"))
    monkeypatch.setenv("KT_HEARTBEAT_INTERVAL", wrong)
    monkeypatch.setattr(config_layers.logger, "handlers", [caplog.handler])
    for in_file, used in (("7", 7), (wrong, 5.0)):
        (tmp_path / "client.yaml").write_text(f"heartbeat_interval: {in_file}")
        assert load_layered_config("client")["heartbeat_interval"] == used
    # Each wrong value is named once, whoever else hears the log.
    assert len(set(map(id, caplog.records))) == 3


def test_a_whole_number_of_seconds_is_a_heartbeat_too(monkeypatch):
    monkeypatch.setenv("KT_HEARTBEAT_INTERVAL", "5")
    interval = load_layered_config("client")["heartbeat_interval"]
    assert interval == 5.0 and isinstance(interval, float)
