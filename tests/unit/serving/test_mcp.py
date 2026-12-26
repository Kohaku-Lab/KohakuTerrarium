"""Ingress identity probes transfer initialization metadata, never job contents."""

import json
import asyncio
import socket
from types import SimpleNamespace

import httpx
import pytest

from kohakuterrarium.hosting.records import write_json
from kohakuterrarium.mcp_server.endpoint import Endpoint, EndpointStore
from kohakuterrarium.mcp_server.management import stop_requested
from kohakuterrarium.mcp_server.service import stop
from kohakuterrarium.serving import mcp as serving_mcp
from kohakuterrarium.serving.mcp import probe_public, serve


@pytest.fixture
async def proxy():
    """A proxy that refuses: its address, and the first line of each request."""
    asked = []

    async def refuse(reader, writer):
        asked.append(await reader.readline())
        writer.write(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n")
        await writer.drain()
        writer.close()
        await writer.wait_closed()

    async with await asyncio.start_server(refuse, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        yield SimpleNamespace(url=f"http://127.0.0.1:{port}", asked=asked)


async def test_public_probe_does_not_contact_environment_proxy(proxy, monkeypatch):
    reached = []

    async def endpoint(reader, writer):
        """The public address itself; it hangs up."""
        reached.append(True)
        writer.close()

    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        monkeypatch.delenv(name.lower(), raising=False)
        monkeypatch.setenv(name, proxy.url)
    monkeypatch.delenv("no_proxy", raising=False)
    monkeypatch.setenv("NO_PROXY", "")
    async with await asyncio.start_server(endpoint, "127.0.0.1", 0) as direct:
        port = direct.sockets[0].getsockname()[1]
        record = Endpoint(
            home_dir="home", public_origin=f"https://127.0.0.1:{port}", secret="a" * 43
        )
        ok, _ = await probe_public(record, "expected")
    assert not ok and reached and proxy.asked == []


async def test_public_probe_explicit_proxy_uses_connect_without_sending_secret(proxy):
    record = Endpoint(
        home_dir="home",
        public_origin="https://example.com",
        secret="a" * 43,
        probe_proxy=proxy.url,
    )
    ok, error = await probe_public(record, "expected")
    assert not ok and record.secret not in error
    assert proxy.asked == [b"CONNECT example.com:443 HTTP/1.1\r\n"]


async def test_public_probe_is_bounded_and_matches_instance(monkeypatch):
    record = Endpoint(
        home_dir="home", public_origin="https://example.com", secret="a" * 43
    )
    seen = []

    def endpoint(request):
        data = json.loads(request.content)
        seen.append(data["method"])
        assert data["method"] == "initialize"
        return httpx.Response(
            200,
            json={"result": {"instructions": "KT instance_id: expected\nTools only."}},
        )

    client_class = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: client_class(
            **kwargs | {"transport": httpx.MockTransport(endpoint)}
        ),
    )
    assert await probe_public(record, "expected") == (True, None)
    ok, error = await probe_public(record, "different")
    assert not ok and "this instance" in error
    assert seen == ["initialize", "initialize"]


async def test_exited_tunnel_discards_inflight_probe(tmp_path, monkeypatch):
    record = Endpoint(
        home_dir="home",
        public_origin="https://example.com",
        secret="a" * 43,
        tunnel="cloudflare",
    )

    class Pipe:
        def close(self):
            pass

    class Child:
        def __init__(self, pid):
            self.pid, self.returncode, self.stdin = pid, None, Pipe()

        def poll(self):
            return self.returncode

        def wait(self, timeout):
            pass

    children = []
    probes = []
    observations = []
    serving = asyncio.get_running_loop().create_future()

    async def probe(*args):
        event = asyncio.Event()
        probes.append(event)
        await event.wait()
        return True, None

    def start(*args):
        child = Child(len(children) + 1)
        children.append(child)
        return child

    async def publish(store, snapshot):
        observations.append(dict(snapshot))
        if len(children) == 1 and probes:
            children[0].returncode = 1
        if len(children) == 2:
            probes[0].set()
            if len(probes) >= 2:
                serving.set_result(None)

    monkeypatch.setattr(serving_mcp, "_start_tunnel", start)
    monkeypatch.setattr(serving_mcp, "probe_public", probe)
    monkeypatch.setattr(serving_mcp, "_publish", publish)
    monkeypatch.setattr(serving_mcp, "stop_requested", lambda *args: False)
    monkeypatch.setattr(
        serving_mcp, "management_snapshot", lambda *args: {"state": "ready"}
    )
    await asyncio.wait_for(
        serving_mcp._monitor(
            SimpleNamespace(home_dir=tmp_path),
            record,
            SimpleNamespace(started=True),
            serving,
            {"run_id": "x", "instance_id": "x", "public_ready": False},
            None,
            None,
        ),
        5,
    )
    assert len(probes) >= 2
    assert not any(s.get("public_ready") for s in observations)


async def test_a_server_stopped_before_it_was_up_ends_at_once(tmp_path):
    """``start`` was cut off, ``stop`` came, and only then the server was ready."""
    store = EndpointStore(tmp_path / "home")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        free = sock.getsockname()[1]
    record = store.configure(
        public_origin="https://example.com", tunnel="external", port=free
    )
    store.save_active("cut-off", record)
    write_json(store.runtime_path, {"run_id": "cut-off", "state": "starting"})
    assert stop(store)["state"] == "stopped"
    with store.instance_lock:
        await asyncio.wait_for(serve(store, "cut-off"), 20)
        assert store.runtime()["state"] == "stopped"
    # Only that start is over.
    assert not stop_requested(store, "next")
