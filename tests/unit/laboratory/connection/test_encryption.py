"""Which connections others on the network can read, through real sockets."""

import asyncio
import datetime
import ipaddress
import ssl

import httpx
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from kohakuterrarium.api.app import create_app
from kohakuterrarium.laboratory._internal import client as client_module
from kohakuterrarium.laboratory._internal.protocol import HelloPayload
from kohakuterrarium.laboratory._internal.transport import ws
from tests.helpers.machines.lab_sockets import Heard, Wire, join, laboratory
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)

ON_HOST = "a worker is connected without encryption"
ON_WORKER = "connected without encryption"


@pytest.fixture
def between_computers(monkeypatch):
    """The addresses of this machine count as those of two computers."""
    monkeypatch.setattr(ws, "on_one_computer", lambda local, peer: False)


@pytest.fixture
def certificate(tmp_path, monkeypatch):
    """A certificate for 127.0.0.1 that this process trusts."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "lab")])
    now = datetime.datetime.now(datetime.timezone.utc)
    address = x509.IPAddress(ipaddress.ip_address("127.0.0.1"))
    signed = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([address]), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    path = tmp_path / "lab.pem"
    path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        + signed.public_bytes(serialization.Encoding.PEM)
    )
    monkeypatch.setenv("SSL_CERT_FILE", str(path))
    context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    context.load_cert_chain(path)
    return context


def test_one_computer_is_told_by_its_addresses():
    assert ws.on_one_computer("127.0.0.1", "127.0.0.1")
    assert ws.on_one_computer("127.0.0.2", "127.0.0.1")
    assert ws.on_one_computer("192.168.1.5", "192.168.1.5")
    assert ws.on_one_computer("::ffff:127.0.0.1", "::ffff:127.0.0.1")
    assert not ws.on_one_computer("192.168.1.5", "192.168.1.6")


async def test_a_worker_on_the_same_computer_is_no_matter(caplog):
    async with laboratory("here") as (host, _worker):
        assert host.unencrypted_clients() == []
    assert ON_WORKER not in caplog.text


async def test_a_worker_without_encryption_works_and_is_named(
    between_computers, caplog
):
    async with laboratory("far") as (host, worker):
        assert host.unencrypted_clients() == ["far"]
        heard = Heard(worker, "test")
        answer = await host.request(
            to_node="far", namespace="test", type="hello", body={}
        )
        assert (answer, len(heard.messages)) == ({"served": True}, 1)
        assert ON_HOST in caplog.text
        assert "wss://" in caplog.text
        await worker.stop()
        await wait_until(lambda: not host.alive_clients())
        assert host.unencrypted_clients() == []


async def test_encryption_in_front_of_the_host_counts(
    between_computers, certificate, caplog
):
    async with laboratory() as (host,), Wire(host, tls=certificate) as wire:
        worker = await join(host, "far", over=wire)
        try:
            assert host.alive_clients() == {"far"}
            assert host.unencrypted_clients() == []
            assert ON_WORKER not in caplog.text
        finally:
            await worker.stop()


async def test_the_addresses_decide_for_a_worker_that_does_not_say(monkeypatch):
    def older(**fields):
        return HelloPayload(**{**fields, "private": None})

    monkeypatch.setattr(client_module, "HelloPayload", older)
    async with laboratory("here") as (host, _worker):
        assert host.unencrypted_clients() == []
        monkeypatch.setattr(ws, "on_one_computer", lambda local, peer: False)
        far = await join(host, "far")
        try:
            assert host.unencrypted_clients() == ["far"]
        finally:
            await far.stop()


async def _clients(page) -> list[dict]:
    return (await page.get("/api/lab/status")).json()["clients"]


async def test_the_status_names_it(between_computers):
    app = create_app(lab_mode="lab-host", lab_bind="127.0.0.1:0", lab_token="t")
    async with app.router.lifespan_context(app):
        worker = await join(app.state.lab_door, "far", "t")
        try:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1"
            ) as page:
                async with asyncio.timeout(30):
                    # The host lists it a moment after it is welcome.
                    while not (rows := await _clients(page)):
                        await asyncio.sleep(0.01)
                [row] = rows
        finally:
            await worker.stop()
    assert row["private"] is False
