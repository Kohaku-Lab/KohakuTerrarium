"""An app from its start to its end, and what it is given."""

import logging
import threading

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api import app as app_mod
from kohakuterrarium.api import deps
from kohakuterrarium.api.machines.joining import parse_bind
from kohakuterrarium.api.routes.catalog import terrariums_scan
from kohakuterrarium.api.routes.catalog.creatures import scan as creatures_scan
from kohakuterrarium.serving import loop_watchdog


@pytest.mark.parametrize(
    "given, expected",
    [("127.0.0.1:8100", ("127.0.0.1", 8100)), ("[::1]:8200", ("[::1]", 8200))],
)
def test_an_address_for_workers(given, expected):
    assert parse_bind(given) == expected
    with pytest.raises(ValueError, match="invalid lab bind"):
        parse_bind(given.rpartition(":")[0].replace(":", ""))


def test_the_folders_it_is_given_are_searched(tmp_path):
    pet = tmp_path / "pets" / "cat"
    team = tmp_path / "teams" / "zoo"
    pet.mkdir(parents=True)
    team.mkdir(parents=True)
    (pet / "config.yaml").write_text("name: cat\n", encoding="utf-8")
    (team / "terrarium.yaml").write_text(
        "terrarium:\n  name: zoo\n  creatures: []\n", encoding="utf-8"
    )
    app = app_mod.create_app([str(pet.parent)], [str(team.parent)])
    try:
        client = TestClient(app)
        for kind, name in (("creatures", "cat"), ("terrariums", "zoo")):
            found = client.get(f"/api/configs/{kind}").json()
            assert name in {row["name"] for row in found}
    finally:
        creatures_scan.set_creatures_dirs([])
        terrariums_scan.set_terrariums_dirs([])


def test_a_request_that_blocks_the_loop_is_named_in_the_log(monkeypatch):
    """A running app watches its own loop, and stops when it shuts down."""
    monkeypatch.setenv("KT_LOOP_STALL_MS", "30")
    monkeypatch.setenv("KT_LOOP_STALL_LOG_SECONDS", "0")
    stacks = []
    named = threading.Event()

    class Handler(logging.Handler):
        def emit(self, record):
            stacks.append(getattr(record, "loop_stack", ""))
            if "block_the_loop" in stacks[-1]:
                named.set()

    app = app_mod.create_app(static_dir=None)

    @app.get("/api/block")
    async def block_the_loop():
        return {"named": named.wait(20)}

    handler = Handler()
    loop_watchdog.logger.addHandler(handler)
    try:
        with TestClient(app) as client:
            assert client.get("/api/block").json() == {"named": True}, stacks
            assert "kt-watchdog" in {t.name for t in threading.enumerate()}
    finally:
        loop_watchdog.logger.removeHandler(handler)
    for thread in threading.enumerate():
        if thread.name == "kt-watchdog":
            thread.join(20)
    assert "kt-watchdog" not in {t.name for t in threading.enumerate()}


@pytest.mark.parametrize("lab_mode", ["standalone", "lab-host"])
def test_every_server_has_a_node_and_the_door_is_open_for_a_lab_host(lab_mode):
    app = app_mod.create_app(
        lab_mode=lab_mode, lab_bind="127.0.0.1:0", lab_token="secret"
    )
    with TestClient(app) as client:
        node = deps.shared_node()
        assert client.get("/readyz").json()["mode"] == lab_mode
        assert client.get("/api/sessions/active").json() == []
        door = getattr(app.state, "lab_door", None)
        assert (door is not None and door.is_open) == (lab_mode == "lab-host")
    assert door is None or not door.is_open
    # The next start of an app in this process gets a node of its own.
    assert deps.shared_node() is not node
    deps.set_service(None)
