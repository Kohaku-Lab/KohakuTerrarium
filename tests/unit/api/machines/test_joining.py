"""The switch for other machines: addresses that come and go, and who may press it."""

import socket
import time
from contextlib import asynccontextmanager

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.accounts.tokens import create_token
from kohakuterrarium.api.auth.accounts.users import create_user
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.api.machines.joining import Joining, JoiningError
from kohakuterrarium.api.routes.identity.audit import joining_findings
from tests.helpers.network.ports import free_port
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)

SWITCH = "/api/lab/joining"
# Two addresses of this computer that stand for ones on a network.
OLD, NEW = "127.0.0.1", "::1"


class Network:
    """What this computer is called on the network now."""

    def __init__(self) -> None:
        self.found: str | None = OLD
        self.lost: set[str] = set()
        self.looks = 0

    def _is_here(self, address: str) -> bool:
        self.looks += 1
        return address not in self.lost

    def joining(self, path) -> Joining:
        return Joining(
            create_app().state,
            path / "machines.json",
            find_address=lambda: self.found,
            is_here=self._is_here,
            look_seconds=0.01,
        )

    @asynccontextmanager
    async def runs(self, path):
        joining = self.joining(path)
        await joining.start()
        try:
            yield joining
        finally:
            await joining.stop()


def _answers(port: int, host: str = OLD) -> bool:
    with socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET) as probe:
        probe.settimeout(5)
        return probe.connect_ex((host, port)) == 0


async def _reaches(port: int, host: str) -> bool:
    return _answers(port, host)


async def test_the_page_never_shows_an_address_the_computer_lost(tmp_path):
    network, port = Network(), free_port(OLD)
    async with network.runs(tmp_path) as joining:
        await joining.change(on=True, port=port)
        assert joining.address == f"ws://{OLD}:{port}"
        # A VPN is what the system prefers now; the address machines know stays.
        network.found = NEW
        looks = network.looks
        await wait_until(lambda: network.looks > looks + 2, timeout=10)
        assert joining.address == f"ws://{OLD}:{port}"

        network.lost, network.found = {OLD}, None
        await wait_until(lambda: joining.reason == "no_network", timeout=10)
        assert (joining.state, joining.address) == ("waiting", None)
        network.found = NEW
        await wait_until(lambda: joining.state == "open", timeout=10)
        assert joining.address == f"ws://[{NEW}]:{port}"
        assert await _reaches(port, NEW) and not await _reaches(port, OLD)


async def test_the_page_can_say_which_address_a_machine_that_left_still_knows(tmp_path):
    """Else nobody learns why it stays away, not even after a restart at the new address."""
    network, port = Network(), free_port(OLD)
    async with network.runs(tmp_path) as joining:
        await joining.change(on=True, port=port)
        assert joining.overview()["former_addresses"] == []
    network.lost, network.found = {OLD}, NEW
    async with network.runs(tmp_path) as joining:
        former = joining.overview()["former_addresses"]
        assert [one["address"] for one in former] == [f"ws://{OLD}:{port}"]
        assert abs(former[0]["until"] - time.time()) < 60
        # The page is told of the next change without being loaded again.
        network.lost, network.found = {NEW}, OLD
        read, shown = joining.version, former

        def page() -> list[str]:
            """What a page shows that reads again whenever it is told to."""
            nonlocal read, shown
            if joining.version != read:
                read, shown = joining.version, joining.overview()["former_addresses"]
            return [one["address"] for one in shown]

        await wait_until(lambda: page()[1:] == [f"ws://[{NEW}]:{port}"], timeout=10)


async def test_a_start_goes_on_where_the_network_is_not_there_yet(tmp_path):
    network, port = Network(), free_port(OLD)
    async with network.runs(tmp_path) as joining:
        await joining.change(on=True, port=port)
    network.found = None
    async with network.runs(tmp_path) as joining:
        assert (joining.state, joining.reason) == ("waiting", "no_network")
        network.found = OLD
        await wait_until(lambda: joining.state == "open", timeout=10)
        await joining.change(on=False)
    async with network.runs(tmp_path) as joining:
        assert joining.state == "closed"


@pytest.mark.parametrize(
    ("address", "place", "joins_at", "listens_at"),
    [
        ("", "home", "ws://127.0.0.1:{port}", OLD),
        (NEW, "home", "ws://[::1]:{port}", NEW),
        ("studio-pc.local", "home", "ws://studio-pc.local:{port}", OLD),
        ("wss://kt.example/lab", "home", "wss://kt.example/lab", OLD),
        ("wss://kt.example/lab", "here", "wss://kt.example/lab", OLD),
        ("wss://kt.example:1/~me/a%20b", "here", "wss://kt.example:1/~me/a%20b", OLD),
        ("host.docker.internal", "here", "ws://host.docker.internal:{port}", OLD),
        ("203.0.113.9", "here", "ws://203.0.113.9:{port}", OLD),
    ],
)
async def test_an_address_of_the_user(tmp_path, address, place, joins_at, listens_at):
    port = free_port(OLD)
    async with Network().runs(tmp_path) as joining:
        await joining.change(on=True, place=place, port=port, address=address)
        assert joining.address == joins_at.format(port=port)
        assert [one for one in (OLD, NEW) if await _reaches(port, one)] == [listens_at]


async def test_an_ip_address_of_another_computer_is_told(tmp_path):
    network = Network()
    network.lost = {"203.0.113.9"}
    async with network.runs(tmp_path) as joining:
        await joining.change(on=True, port=free_port(OLD), address="203.0.113.9")
        assert (joining.state, joining.reason) == ("waiting", "address_not_here")


@pytest.mark.parametrize(
    "address",
    [
        "http://kt.example",
        "ws://",
        "ws://kt.example:no",
        "ws://me:secret@kt.example",
        "kt.example:8100",
        "kt.example; rm -rf /",
        "a b",
        "a(b)",
        "ws://kt.example/$(id)",
        "ws://kt.example/lab?a=1&b=2",
        "wss://kt.example/a;b",
        "wss://kt.example/a'b",
    ],
)
async def test_what_is_no_address_changes_nothing(tmp_path, address):
    async with Network().runs(tmp_path) as joining:
        await joining.change(on=True, port=free_port(OLD))
        before = joining.overview()
        with pytest.raises(JoiningError, match="address_wrong"):
            await joining.change(address=address)
        assert joining.overview() == before


async def test_the_audit_tells_what_others_can_reach(tmp_path):
    network = Network()
    async with network.runs(tmp_path) as joining:
        await joining.change(on=True, port=free_port(OLD))
        assert joining_findings(joining) == [], "only this computer reaches it"
        # The loopback address by a name that nothing takes for it.
        network.found = "LOCALHOST"
        network.lost = {OLD}
        await wait_until(lambda: "LOCALHOST" in (joining.address or ""), timeout=10)
        (finding,) = joining_findings(joining)
        assert (finding.id, finding.fix) == ("reach.machines", "machines_off")
        assert joining.address in finding.as_dict()["meaning"]
        await joining.change(on=False)
        assert joining_findings(joining) == []


def test_with_accounts_only_an_administrator_has_the_switch(tmp_path):
    _reset_migration_state_for_tests()
    ensure_migrated()
    with connection() as conn:
        bearer = {
            name: create_token(
                conn, user_id=create_user(conn, name, "x", role=role).id, name="t"
            )[0]
            for name, role in (("ann", "admin"), ("eve", "admin"), ("bob", "user"))
        }
    app = create_app()
    app.state.auth_config = AuthConfig(multi_user="required")
    body = {"on": True, "place": "here", "port": free_port(OLD)}

    def ask(method: str, path: str, name: str = "", **more):
        headers = {"Authorization": f"Bearer {bearer[name]}"} if name else {}
        return client.request(method, SWITCH + path, headers=headers, **more)

    try:
        with TestClient(app) as client:
            for name, status in (("", 401), ("bob", 403)):
                assert ask("PUT", "", name, json=body).status_code == status
                assert ask("GET", "", name).status_code == status
            assert ask("GET", "", "ann").json()["state"] == "closed"
            assert ask("PUT", "", "ann", json=body).json()["state"] == "open"
            assert ask("GET", "/token", "bob").status_code == 403
            tokens = [ask("GET", "/token", n).json()["token"] for n in ("ann", "eve")]
            assert len(set(tokens)) == 2, "each has machines of their own"
            assert ask("GET", "/token", "eve").json()["token"] == tokens[1]
            assert _answers(body["port"])
        assert not _answers(body["port"]), "it closes with the server"
    finally:
        set_service(None)
