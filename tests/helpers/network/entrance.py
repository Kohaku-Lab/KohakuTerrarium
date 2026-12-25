"""An entrance in front of any app, for tests: gate, desk and devices in one folder."""

from pathlib import Path

from fastapi.testclient import TestClient

from kohakuterrarium.api.remote_access.entrance.address import Address
from kohakuterrarium.api.remote_access.entrance.connections import Connections
from kohakuterrarium.api.remote_access.entrance.gate import EntranceGate
from kohakuterrarium.api.remote_access.pairing.desks import PairingDesks
from kohakuterrarium.api.remote_access.pairing.devices import DeviceStore

# The host a ``TestClient`` asks for.
HERE = Address("http://testserver", "home")


class Entrance:
    """The parts of one entrance, open for pairing."""

    def __init__(self, app, folder: Path, address: Address = HERE) -> None:
        self.desks = PairingDesks(lambda: None)
        self.desk = self.desks.main
        self.devices = DeviceStore(folder / "devices.json")
        self.connections = Connections(lambda: None)
        self.gate = EntranceGate(app, self.desks, self.devices, self.connections)
        self.gate.address = address
        self.gate.pairing_open = True

    def client(self, **options) -> TestClient:
        """A client on this computer, which is where a tunnel program runs too."""
        return TestClient(
            self._serve,
            base_url=self.gate.address.origin,
            client=("127.0.0.1", 5000),
            **options,
        )

    async def _serve(self, scope, receive, send) -> None:
        if scope["type"] != "lifespan":
            await self.gate(scope, receive, send)
            return
        for step in ("startup", "shutdown"):
            await receive()
            await send({"type": f"lifespan.{step}.complete"})

    def pair(self, name: str = "iPhone, Safari") -> dict[str, str]:
        """Headers of a device that is allowed at this entrance."""
        address = self.gate.address
        _, cookie = self.devices.add(name, address.place)
        return {"Cookie": f"{address.cookie_name}={cookie}"}
