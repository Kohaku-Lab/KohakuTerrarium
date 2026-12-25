"""Tests for ``kohakuterrarium.browser.network.proxy`` and its dialling, over real loopback sockets."""

import asyncio
import contextlib
import errno
import os
import socket

import pytest

from kohakuterrarium.browser.network import dial as dial_module
from kohakuterrarium.browser.network import proxy as proxy_module
from kohakuterrarium.browser.network.dial import failure_reason, lacks_local_port
from kohakuterrarium.browser.network.policy import NetworkPolicy
from kohakuterrarium.browser.network.proxy import (
    BLOCKED_HEADER,
    EgressRecord,
    FilteringProxy,
)

PUBLIC = "203.0.113.5"
PUBLIC_2 = "203.0.113.6"
PRIVATE = "10.0.0.5"
BLOCKED = BLOCKED_HEADER.lower()
GREETING = b"greeting\n"
LIMIT_S = 10


class LoopbackServer:
    """A loopback TCP server whose per-connection behaviour is a coroutine."""

    def __init__(self, handler):
        self.handler = handler
        self.connections = 0
        self.received: list[bytes] = []
        self.left_over: list[bytes] = []
        self.closed_by_peer = asyncio.Event()
        self._writers: set[asyncio.StreamWriter] = set()
        self._server: asyncio.base_events.Server | None = None

    async def start(self):
        self._server = await asyncio.start_server(self._serve, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]
        return self

    async def _serve(self, reader, writer):
        self.connections += 1
        self._writers.add(writer)
        try:
            await self.handler(self, reader, writer)
        except (ConnectionError, asyncio.IncompleteReadError):
            pass
        finally:
            await hang_up(writer)

    async def close(self):
        self._server.close()
        for writer in list(self._writers):
            writer.close()
        await self._server.wait_closed()


async def hang_up(writer):
    writer.close()
    with contextlib.suppress(OSError):
        await writer.wait_closed()


async def within(awaitable):
    return await asyncio.wait_for(awaitable, LIMIT_S)


async def until(predicate):
    async with asyncio.timeout(LIMIT_S):
        while not predicate():
            await asyncio.sleep(0.01)


def parse_head(head: bytes) -> tuple[str, dict[str, str]]:
    lines = head.decode("latin-1").split("\r\n")
    pairs = [line.split(":", 1) for line in lines[1:] if line]
    return lines[0], {name.strip().lower(): value.strip() for name, value in pairs}


async def read_request(reader):
    line, headers = parse_head(await reader.readuntil(b"\r\n\r\n"))
    body = b""
    if "content-length" in headers:
        body = await reader.readexactly(int(headers["content-length"]))
    elif headers.get("transfer-encoding") == "chunked":
        while True:
            size = int((await reader.readline()).split(b";")[0], 16)
            if size == 0:
                await reader.readuntil(b"\r\n\r\n")
                break
            body += (await reader.readexactly(size + 2))[:-2]
    return line, headers, body


async def http_echo(server, reader, writer):
    """Answers a request with its own body; ``left_over`` is what came after it."""
    line, headers, body = await read_request(reader)
    server.received.append(body)
    server.last_request = (line, headers)
    writer.write(
        b"HTTP/1.1 200 OK\r\nConnection: keep-alive\r\nKeep-Alive: timeout=5\r\n"
        + f"Content-Length: {len(body)}\r\n\r\n".encode()
        + body
    )
    await writer.drain()
    writer.write_eof()
    server.left_over.append(await reader.read())


async def tcp_echo(server, reader, writer):
    writer.write(GREETING)
    await writer.drain()
    while data := await reader.read(65536):
        server.received.append(data)
        writer.write(data)
        await writer.drain()
    server.closed_by_peer.set()
    writer.write(b"bye")
    await writer.drain()


class Seams:
    """Resolver and dialer seams: names map to IPs, IPs map to loopback servers."""

    def __init__(self, names=None, routes=None):
        self.names = dict(names or {})
        self.routes = dict(routes or {})
        self.resolved: list[str] = []
        self.dialed: list[tuple[str, int]] = []

    async def resolve(self, host, port):
        self.resolved.append(host)
        answer = self.names.get(host)
        if answer is None:
            raise OSError(f"no such host {host}")
        return answer() if callable(answer) else list(answer)

    async def dial(self, host, port):
        """Connects as the OS would: a name given here is resolved a second time."""
        self.dialed.append((host, port))
        target = self.routes.get(host)
        if target is None and host in self.names:
            target = self.routes.get((await self.resolve(host, port))[0])
        if target is None:
            raise ConnectionRefusedError(f"nothing at {host}")
        return await asyncio.open_connection("127.0.0.1", target.port)


def assert_no_proxy_tasks(before):
    """No task started after ``before`` is still pending, test servers aside."""
    leftover = [
        task
        for task in asyncio.all_tasks() - before - {asyncio.current_task()}
        if not task.done() and task.get_coro().__qualname__ != "LoopbackServer._serve"
    ]
    assert not leftover, leftover


@pytest.fixture
async def make_proxy():
    """Starts proxies; closing them leaves no task behind."""
    before = asyncio.all_tasks()
    proxies: list[FilteringProxy] = []

    async def make(policy=None, seams=None, **kwargs):
        if seams is not None:
            kwargs.setdefault("resolver", seams.resolve)
            kwargs.setdefault("dialer", seams.dial)
        proxy = FilteringProxy(policy or NetworkPolicy(), **kwargs)
        await proxy.start()
        proxies.append(proxy)
        return proxy

    yield make
    for proxy in proxies:
        await within(proxy.close())
    assert_no_proxy_tasks(before)


@pytest.fixture
async def servers(make_proxy):
    """Loopback test servers, closed before the proxies are checked for leftovers."""
    started: list[LoopbackServer] = []

    async def make(handler=http_echo):
        server = await LoopbackServer(handler).start()
        started.append(server)
        return server

    yield make
    for server in started:
        await server.close()


@pytest.fixture
def public(servers, make_proxy):
    """``(proxy, server)``: a proxy through which ``public.test`` is one loopback server."""

    async def make(handler=http_echo, policy=None, **kwargs):
        server = await servers(handler)
        seams = Seams({"public.test": [PUBLIC]}, {PUBLIC: server})
        return await make_proxy(policy, seams, **kwargs), server

    return make


@contextlib.asynccontextmanager
async def client(proxy, raw: bytes = b""):
    """A connection to ``proxy`` that has sent ``raw``."""
    reader, writer = await asyncio.open_connection("127.0.0.1", proxy.port)
    try:
        writer.write(raw)
        await writer.drain()
        yield reader, writer
    finally:
        await hang_up(writer)


@contextlib.asynccontextmanager
async def tunnel(proxy, target="public.test:443"):
    """An open tunnel to a ``tcp_echo`` server whose greeting was read."""
    async with client(proxy, connect(target)) as (reader, writer):
        head = await within(reader.readuntil(b"\r\n\r\n"))
        assert head.startswith(b"HTTP/1.1 200"), head
        assert await within(reader.readexactly(len(GREETING))) == GREETING
        yield reader, writer


async def assert_echoes(reader, writer, data=b"alive"):
    writer.write(data)
    await writer.drain()
    assert await within(reader.readexactly(len(data))) == data


async def exchange(proxy, raw: bytes) -> tuple[int, dict[str, str], bytes]:
    """Status, headers and body of the answer to ``raw``."""
    async with client(proxy, raw) as (reader, _):
        head, _, body = (await within(reader.read())).partition(b"\r\n\r\n")
    line, headers = parse_head(head)
    return int(line.split(" ")[1]), headers, body


def connect(target: str) -> bytes:
    return f"CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n\r\n".encode()


def get(url: str, extra: str = "") -> bytes:
    return f"GET {url} HTTP/1.1\r\nHost: ignored.example\r\n{extra}\r\n".encode()


GET_PUBLIC = get("http://public.test/")


class TestPlainHttp:
    async def test_a_request_is_forwarded_in_origin_form_on_a_connection_of_its_own(
        self, servers, make_proxy
    ):
        upstream = await servers()
        seams = Seams({"public.test": [PUBLIC]}, {PUBLIC: upstream})
        proxy = await make_proxy(seams=seams)
        status, headers, _ = await exchange(
            proxy,
            get(
                "http://Public.Test:8080/hello?x=1",
                "Proxy-Connection: keep-alive\r\nConnection: X-Hop\r\nX-Hop: drop-me\r\n"
                "X-Keep: yes\r\nProxy-Authorization: Basic abc\r\n",
            ),
        )
        assert status == 200
        line, sent = upstream.last_request
        assert line == "GET /hello?x=1 HTTP/1.1"
        assert sent == {
            "host": "Public.Test:8080",
            "x-keep": "yes",
            "connection": "close",
        }
        assert headers["connection"] == "close" and "keep-alive" not in headers
        assert seams.dialed == [(PUBLIC, 8080)]
        assert proxy.recent() == [
            EgressRecord("public.test", 8080, "GET", False, "ok", PUBLIC)
        ]
        assert proxy.drain_blocked() == []

    async def test_bodies_arrive_intact_and_nothing_after_them_is_forwarded(
        self, public
    ):
        proxy, upstream = await public()
        body = os.urandom(300_000)
        head = b"POST http://public.test/form HTTP/1.1\r\n"
        length = f"Content-Length: {len(body)}\r\n\r\n".encode()
        smuggled = get("http://private.test/")
        status, _, echoed = await exchange(proxy, head + length + body + smuggled)
        assert (status, echoed) == (200, body)

        chunked = b"5;ext=1\r\nhello\r\n6\r\n world\r\n0\r\nX-Trailer: t\r\n\r\n"
        raw = head + b"Transfer-Encoding: chunked\r\n\r\n" + chunked
        assert (await exchange(proxy, raw))[0] == 200
        assert upstream.received == [body, b"hello world"]
        await until(lambda: len(upstream.left_over) == 2)
        assert upstream.left_over == [b"", b""] and upstream.connections == 2

    async def test_a_response_is_streamed_while_the_server_still_holds_back(
        self, public
    ):
        chunk, release = b"x" * 65536, asyncio.Event()

        async def big(server, reader, writer):
            await read_request(reader)
            writer.write(b"HTTP/1.1 200 OK\r\n\r\n" + chunk)
            await writer.drain()
            await release.wait()
            for _ in range(63):
                writer.write(chunk)
                await writer.drain()

        proxy, _ = await public(big)
        async with client(proxy, GET_PUBLIC) as (reader, _):
            assert b" 200 " in await within(reader.readuntil(b"\r\n\r\n"))
            assert await within(reader.readexactly(len(chunk))) == chunk
            release.set()
            assert await within(reader.read()) == chunk * 63

    async def test_a_client_that_leaves_ends_the_upstream_connection(self, public):
        async def keeps_open(server, reader, writer):
            await read_request(reader)
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 1000\r\n\r\npartial")
            await writer.drain()
            await reader.read()
            server.closed_by_peer.set()

        proxy, upstream = await public(keeps_open)
        async with client(proxy, GET_PUBLIC) as (reader, _):
            await within(reader.readuntil(b"partial"))
        await within(upstream.closed_by_peer.wait())

    async def test_answers_that_are_no_http(self, public):
        async def raw(server, reader, writer):
            await read_request(reader)
            writer.write(server.answer)
            await writer.drain()

        proxy, upstream = await public(raw)
        upstream.answer = b"not http at all"
        async with client(proxy, GET_PUBLIC) as (reader, _):
            assert await within(reader.read()) == upstream.answer
        upstream.answer = b"HTTP/1.1 200 OK\r\nX: " + b"a" * 200_000 + b"\r\n\r\n"
        assert (await exchange(proxy, GET_PUBLIC))[0] == 502

    async def test_a_server_cannot_forge_the_blocked_header(self, public):
        async def forging(server, reader, writer):
            await read_request(reader)
            writer.write(
                b"HTTP/1.1 403 Forbidden\r\nX-KT-Browser-Blocked: loopback\r\n"
                b"x-kt-browser-blocked: twice\r\nX-Other: kept\r\n\r\nfake"
            )
            await writer.drain()

        proxy, _ = await public(forging)
        status, headers, body = await exchange(proxy, GET_PUBLIC)
        assert (status, body) == (403, b"fake")
        assert BLOCKED not in headers and headers["x-other"] == "kept"
        assert proxy.drain_blocked() == []


class TestTunnel:
    async def test_bytes_go_both_ways_with_half_close(self, public):
        proxy, upstream = await public(tcp_echo)
        async with client(proxy, connect("public.test:443") + b"early") as (r, w):
            assert (await within(r.readuntil(b"\r\n\r\n"))).startswith(b"HTTP/1.1 200")
            assert await within(r.readexactly(14)) == GREETING + b"early"
            await assert_echoes(r, w, os.urandom(200_000))
            w.write_eof()
            await within(upstream.closed_by_peer.wait())
            assert await within(r.read()) == b"bye"
        assert proxy.recent() == [
            EgressRecord("public.test", 443, "CONNECT", False, "ok", PUBLIC)
        ]

    async def test_without_seams_the_machine_resolves_and_dials(
        self, servers, make_proxy
    ):
        upstream = await servers(tcp_echo)
        proxy = await make_proxy(NetworkPolicy(allow_loopback=True))
        async with tunnel(proxy, f"127.0.0.1:{upstream.port}"):
            pass
        await proxy.set_policy(NetworkPolicy())
        status, headers, _ = await exchange(proxy, connect("localhost:9"))
        assert (status, headers[BLOCKED]) == (403, "loopback")

    async def test_a_tunnel_idle_in_both_directions_is_closed(self, public):
        proxy, _ = await public(tcp_echo, idle_timeout=0.2)
        async with tunnel(proxy) as (reader, _):
            assert await within(reader.read()) == b""

    async def test_traffic_in_one_direction_keeps_a_tunnel_open(self, public):
        async def ticker(server, reader, writer):
            for _ in range(8):
                writer.write(b".")
                await writer.drain()
                await asyncio.sleep(0.1)

        proxy, _ = await public(ticker, idle_timeout=0.35)
        async with client(proxy, connect("public.test:443")) as (reader, _):
            await within(reader.readuntil(b"\r\n\r\n"))
            assert await within(reader.read()) == b"." * 8


class TestPolicy:
    @pytest.mark.parametrize(
        "refuse,code,reason",
        [
            ({"block_hosts": ("evil.test",)}, "blocked_host", b"is in block_hosts"),
            ({"external_check": lambda *_: "mode deny"}, "external", b"mode deny"),
        ],
        ids=["block_hosts", "external_check"],
    )
    async def test_a_refused_name_is_never_resolved(
        self, make_proxy, refuse, code, reason
    ):
        seams = Seams({"evil.test": [PUBLIC]})
        proxy = await make_proxy(NetworkPolicy(**refuse), seams)
        for raw in (get("http://evil.test/x"), connect("EVIL.test.:443")):
            status, headers, body = await exchange(proxy, raw)
            assert (status, headers[BLOCKED]) == (403, code)
            assert b"evil.test" in body and reason in body
            assert int(headers["content-length"]) == len(body)
        assert seams.resolved == [] and seams.dialed == []
        assert proxy.drain_blocked() == [
            EgressRecord("evil.test", 80, "GET", True, code),
            EgressRecord("evil.test", 443, "CONNECT", True, code),
        ]
        assert proxy.drain_blocked() == [] and len(proxy.recent()) == 2

    @pytest.mark.parametrize(
        "name,address,flags,code",
        [
            ("public.test", PRIVATE, (), "private"),
            ("public.test", "127.0.0.1", (), "loopback"),
            ("public.test", "100.64.1.1", (), "cgnat"),
            ("public.test", "fd00::1", (), "unique_local"),
            ("public.test", "169.254.169.254", ("loopback", "private"), "link_local"),
            ("public.test", "fe80::1", ("loopback", "private"), "link_local"),
            ("public.test", "::ffff:169.254.169.254", ("private",), "link_local"),
            ("2130706433", "127.0.0.1", (), "loopback"),
        ],
    )
    async def test_a_harmless_name_with_a_forbidden_address_is_blocked(
        self, make_proxy, name, address, flags, code
    ):
        seams = Seams({name: [address]})
        policy = NetworkPolicy(**{f"allow_{flag}": True for flag in flags})
        proxy = await make_proxy(policy, seams)
        status, headers, _ = await exchange(proxy, get(f"http://{name}/"))
        assert (status, headers[BLOCKED]) == (403, code)
        assert seams.dialed == []
        assert proxy.drain_blocked()[0].address == address

    async def test_a_blocked_address_is_refused_under_every_name(
        self, servers, make_proxy
    ):
        upstream = await servers()
        seams = Seams({"other.test": ["127.0.0.1"]}, {"127.0.0.1": upstream})
        policy = NetworkPolicy(block_hosts=("127.0.0.1:8001",), allow_loopback=True)
        proxy = await make_proxy(policy, seams)
        status, headers, _ = await exchange(proxy, get("http://other.test:8001/"))
        assert (status, headers[BLOCKED], seams.dialed) == (403, "blocked_host", [])
        assert (await exchange(proxy, get("http://other.test:8002/")))[0] == 200

    async def test_the_address_that_was_checked_is_the_one_connected_to(
        self, servers, make_proxy
    ):
        good, internal = await servers(), await servers()
        answers = iter([[PUBLIC], [PRIVATE]])
        seams = Seams(
            {"rebind.test": lambda: next(answers)}, {PUBLIC: good, PRIVATE: internal}
        )
        proxy = await make_proxy(seams=seams)
        assert (await exchange(proxy, get("http://rebind.test/")))[0] == 200
        assert seams.resolved == ["rebind.test"] and seams.dialed == [(PUBLIC, 80)]
        assert (good.connections, internal.connections) == (1, 0)

    async def test_only_allowed_addresses_of_a_name_are_dialled_until_one_answers(
        self, servers, make_proxy
    ):
        seams = Seams(
            {"multi.test": [PRIVATE, "127.0.0.1", "169.254.1.1", PUBLIC_2, PUBLIC]},
            {PUBLIC: await servers()},
        )
        proxy = await make_proxy(seams=seams)
        assert (await exchange(proxy, get("http://multi.test/")))[0] == 200
        assert seams.dialed == [(PUBLIC_2, 80), (PUBLIC, 80)]
        assert proxy.recent()[-1].address == PUBLIC

    async def test_an_ipv4_mapped_literal_is_judged_as_its_ipv4_address(
        self, servers, make_proxy
    ):
        mapped = "::ffff:127.0.0.1"
        seams = Seams(routes={mapped: await servers(tcp_echo)})
        proxy = await make_proxy(seams=seams)
        status, headers, _ = await exchange(proxy, connect(f"[{mapped}]:443"))
        assert (status, headers[BLOCKED], seams.dialed) == (403, "loopback", [])
        await proxy.set_policy(NetworkPolicy(allow_loopback=True))
        async with tunnel(proxy, "[::FFFF:127.0.0.1]:443"):
            assert seams.resolved == [] and seams.dialed == [(mapped, 443)]


def running(method: str) -> bool:
    """Whether a task of a proxy runs ``method``."""
    names = [task.get_coro().__qualname__ for task in asyncio.all_tasks()]
    return f"FilteringProxy.{method}" in names


class TestOpenConnections:
    """What happens to connections that are open when the rules change."""

    async def test_a_new_policy_drops_open_tunnels_and_keeps_listening(
        self, servers, make_proxy
    ):
        upstream = await servers(tcp_echo)
        names = {"public.test": [PUBLIC], "other.test": [PUBLIC]}
        proxy = await make_proxy(seams=Seams(names, {PUBLIC: upstream}))
        async with (
            tunnel(proxy) as (first, _),
            tunnel(proxy, "other.test:443") as (
                second,
                _,
            ),
        ):
            await proxy.set_policy(NetworkPolicy(block_hosts=("public.test",)))
            assert await within(first.read()) == await within(second.read()) == b""
            await within(upstream.closed_by_peer.wait())
        assert (await exchange(proxy, connect("public.test:443")))[0] == 403
        async with tunnel(proxy, "other.test:443") as streams:
            await assert_echoes(*streams)

    @pytest.mark.parametrize("by", ["host", "address"])
    async def test_a_rejudge_cuts_only_what_is_now_refused(
        self, servers, make_proxy, by
    ):
        upstream, refused = await servers(tcp_echo), set()
        seams = Seams(
            {"public.test": [PUBLIC], "lan.test": [PRIVATE]},
            {PUBLIC: upstream, PRIVATE: upstream},
        )
        policy = NetworkPolicy(
            allow_private=True,
            external_check=lambda host, port: "gone" if host in refused else None,
        )
        proxy = await make_proxy(policy, seams, rejudge_interval=60)
        async with tunnel(proxy) as kept, tunnel(proxy, "lan.test:443") as (cut, _):
            assert sorted(proxy.open_connections()) == [
                ("lan.test", 443),
                ("public.test", 443),
            ]
            assert await proxy.rejudge() == 0
            if by == "host":
                refused.add("lan.test")
            else:
                await proxy.set_policy(NetworkPolicy(), drop=False)
            assert await proxy.rejudge() == 1
            assert await within(cut.read()) == b""
            assert proxy.open_connections() == [("public.test", 443)]
            await assert_echoes(*kept)
        code = {"host": "external", "address": "private"}[by]
        assert proxy.drain_blocked() == [
            EgressRecord("lan.test", 443, "CONNECT", True, code, PRIVATE)
        ]

    async def test_the_interval_rejudges_again_after_a_time_without_connections(
        self, public
    ):
        verdict: list[str | None] = [None]
        policy = NetworkPolicy(external_check=lambda host, port: verdict[0])
        proxy, _ = await public(tcp_echo, policy, rejudge_interval=0.02)
        async with tunnel(proxy):
            assert running("_watch")
        await until(lambda: not running("_watch"))
        async with tunnel(proxy) as (reader, _):
            verdict[0] = "network access denied"
            assert await within(reader.read()) == b""

    async def test_a_connection_that_was_never_made_is_not_rejudged(self, make_proxy):
        refused = []
        policy = NetworkPolicy(external_check=lambda *_: refused and "gone" or None)
        proxy = await make_proxy(policy, Seams(), rejudge_interval=60)
        async with client(proxy, get("http://nowhere.test/")) as (reader, _):
            assert b" 502 " in await within(reader.readuntil(b"\r\n\r\n"))
            assert proxy.open_connections() == []
            mark = proxy.mark()
            refused.append(True)
            assert await proxy.rejudge() == 0 and proxy.since(mark) == []


class TestRequestsThatGetNoAnswerFromTheSite:
    @pytest.mark.parametrize(
        "raw",
        [
            b"garbage\r\n\r\n",
            b"\xff\xfe\r\n\r\n",
            get("/"),
            get("/?next=http://public.test/"),
            b"GET http://public.test/ HTTP/2.0\r\n\r\n",
            b"G@T http://public.test/ HTTP/1.1\r\n\r\n",
            get("http://public.test/", "Bad Header: x\r\n"),
            get("http://public.test/", "NoColon\r\n"),
            get("http://public.test/", "A: b\r\n folded\r\n"),
            get("http://public.test/", "Content-Length: x\r\n"),
            get("http://public.test/", "Content-Length: 1\r\nContent-Length: 2\r\n"),
            get(
                "http://public.test/",
                "Content-Length: 1\r\nTransfer-Encoding: chunked\r\n",
            ),
            get("http://public.test/", "Transfer-Encoding: gzip\r\n"),
            get("http://exa mple.test/"),
            get("http://user:pw@public.test/"),
            get("http://u@public.test:abc/"),
            get("http://[::1/"),
            get("http://public.test:0/"),
            get("http://public.test:99999/"),
            get("ftp://public.test:99999/"),
            connect("public.test"),
            connect("public.test:"),
            connect("public.test:0"),
            connect("public.test:99999"),
            connect("[::1"),
            connect("http://public.test/"),
            connect("bad/host.test:443"),
        ],
    )
    async def test_malformed_requests_get_400(self, make_proxy, raw):
        seams = Seams({"public.test": [PUBLIC]})
        status, headers, _ = await exchange(await make_proxy(seams=seams), raw)
        assert (status, headers["connection"], seams.dialed) == (400, "close", [])

    @pytest.mark.parametrize(
        "raw,status,code",
        [
            (get("https://public.test/"), 403, "scheme"),
            (
                get("http://public.test/", f"X: {'a' * 200_000}\r\n"),
                431,
                "head_too_large",
            ),
        ],
        ids=["https", "oversized"],
    )
    async def test_other_requests_that_are_refused(self, make_proxy, raw, status, code):
        seams = Seams({"public.test": [PUBLIC]})
        proxy = await make_proxy(seams=seams, max_head_bytes=4096)
        answer, headers, _ = await exchange(proxy, raw)
        assert (answer, headers[BLOCKED], seams.dialed) == (status, code, [])

    @pytest.mark.parametrize(
        "body",
        [
            b"Transfer-Encoding: chunked\r\n\r\nzz\r\n",
            b"Transfer-Encoding: chunked\r\n\r\n5\r\nhelloXX",
            b"Transfer-Encoding: chunked\r\n\r\n" + b"0" * 8192 + b"\r\n",
            b"Content-Length: 100\r\n\r\nonly-ten-b",
        ],
        ids=["size", "chunk_end", "long_size", "short"],
    )
    async def test_a_broken_body_ends_both_connections(self, public, body):
        async def capture(server, reader, writer):
            server.received.append(await reader.read())

        proxy, upstream = await public(capture, max_head_bytes=4096)
        raw = b"POST http://public.test/ HTTP/1.1\r\n" + body
        async with client(proxy, raw) as (reader, writer):
            writer.write_eof()
            assert await within(reader.read()) == b""
        await until(lambda: upstream.received)
        assert b"helloXX" not in upstream.received[0]

    async def test_a_connection_that_asks_nothing_or_breaks_the_dialler_is_closed(
        self, make_proxy
    ):
        async def broken(host, port):
            raise RuntimeError("dialer bug")

        seams = Seams({"public.test": [PUBLIC]})
        proxy = await make_proxy(seams=seams, dialer=broken, head_timeout=0.2)
        for raw in (b"", b"GET http://public.test/ HTT", GET_PUBLIC):
            async with client(proxy, raw) as (reader, _):
                assert await within(reader.read()) == b"", raw

    @pytest.mark.parametrize("chatty", [False, True])
    async def test_a_refused_client_that_stays_is_let_go(
        self, make_proxy, monkeypatch, chatty
    ):
        monkeypatch.setattr(proxy_module, "LINGER_TIMEOUT_S", 30 if chatty else 0.2)
        monkeypatch.setattr(proxy_module, "LINGER_BYTES", 10)
        proxy = await make_proxy(NetworkPolicy(block_hosts=("evil.test",)), Seams())
        raw = get("http://evil.test/") + b"x" * (100 if chatty else 0)
        async with client(proxy, raw) as (reader, _):
            assert (await within(reader.read())).startswith(b"HTTP/1.1 403 ")
            assert chatty or running("_handle")
            await until(lambda: not running("_handle"))


class TestDialling:
    @pytest.mark.parametrize(
        "names,dial,code,detail",
        [
            ({"public.test": [PUBLIC]}, None, "upstream", "the connection was refused"),
            ({"public.test": [PUBLIC]}, "hangs", "upstream", "no answer in time"),
            ({}, None, "resolve_failed", ""),
            ({"public.test": []}, None, "resolve_failed", ""),
        ],
        ids=["refused", "timeout", "unknown_name", "no_address"],
    )
    async def test_a_site_out_of_reach_is_502_and_not_a_blocked_request(
        self, make_proxy, names, dial, code, detail
    ):
        async def hangs(host, port):
            await asyncio.Event().wait()

        more = {"dialer": hangs, "connect_timeout": 0.1} if dial else {}
        proxy = await make_proxy(seams=Seams(names), **more)
        status, headers, _ = await exchange(proxy, GET_PUBLIC)
        assert (status, headers[BLOCKED]) == (502, code)
        record = proxy.recent()[-1]
        assert (record.blocked, record.code, record.detail) == (False, code, detail)
        assert proxy.drain_blocked() == []

    async def test_a_dial_without_a_local_port_is_repeated(
        self, servers, make_proxy, monkeypatch
    ):
        monkeypatch.setattr(dial_module, "LOCAL_PORT_PAUSE_S", 0)
        upstream = await servers()
        short = [OSError(errno.ENOBUFS, "none"), OSError(errno.EADDRINUSE, "in use")]
        dialed = []

        async def dial(host, port):
            dialed.append(host)
            if short:
                raise short.pop()
            return await asyncio.open_connection("127.0.0.1", upstream.port)

        proxy = await make_proxy(seams=Seams({"public.test": [PUBLIC]}), dialer=dial)
        assert (await exchange(proxy, GET_PUBLIC))[0] == 200
        assert dialed == [PUBLIC] * 3 and upstream.connections == 1
        assert [record.code for record in proxy.recent()] == ["ok"]

    async def test_a_lasting_shortage_of_local_ports_is_told(
        self, make_proxy, monkeypatch
    ):
        monkeypatch.setattr(dial_module, "LOCAL_PORT_PAUSE_S", 0)
        dialed = []

        async def dial(host, port):
            dialed.append(host)
            if host == PUBLIC_2:
                raise ConnectionRefusedError("refused")
            raise OSError(errno.EADDRNOTAVAIL, "no ports")

        seams = Seams({"public.test": [PUBLIC, PUBLIC_2]})
        proxy = await make_proxy(seams=seams, dialer=dial)
        status, headers, _ = await exchange(proxy, GET_PUBLIC)
        assert (status, headers[BLOCKED]) == (502, "upstream")
        assert dialed == [PUBLIC, PUBLIC_2, PUBLIC, PUBLIC]
        assert proxy.recent()[-1].detail == "this computer had no free network port"

    async def test_the_machine_reports_a_tied_local_port_as_its_own_shortage(self):
        with (
            socket.socket() as server,
            socket.socket() as first,
            socket.socket() as again,
        ):
            server.bind(("127.0.0.1", 0))
            server.listen()
            for sock in (first, again):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            first.bind(("127.0.0.1", 0))
            first.connect(server.getsockname())
            again.setblocking(False)
            loop = asyncio.get_running_loop()
            with pytest.raises(OSError) as caught:
                again.bind(first.getsockname())
                await loop.sock_connect(again, server.getsockname())
        assert lacks_local_port(caught.value), caught.value

    async def test_the_machine_reports_a_refused_connection_as_the_other_side(self):
        with socket.socket() as closed:
            closed.bind(("127.0.0.1", 0))
            address = closed.getsockname()
        with pytest.raises(OSError) as caught:
            await asyncio.open_connection(*address)
        assert failure_reason(caught.value) == "the connection was refused"


class TestLog:
    async def test_a_position_in_the_bounded_log(self, make_proxy):
        proxy = await make_proxy(
            NetworkPolicy(block_hosts=("*.test",)), Seams(), log_size=3
        )

        async def ask(*names):
            for name in names:
                await exchange(proxy, get(f"http://{name}.test/"))

        def hosts(records):
            return [record.host.removesuffix(".test") for record in records]

        await ask("early")
        mark = proxy.mark()
        assert proxy.since(mark) == []
        await ask("h0", "h1")
        assert hosts(proxy.since(mark)) == ["h0", "h1"]
        await ask("h2", "h3", "h4")
        assert hosts(proxy.since(mark)) == ["h2", "h3", "h4"]
        assert hosts(proxy.drain_blocked()) == ["h2", "h3", "h4"]
        assert proxy.since(proxy.mark()) == []

    async def test_forgotten_records_are_left_out_and_equal_ones_stay(self, make_proxy):
        policy = NetworkPolicy(block_hosts=("a.test", "b.test"))
        proxy = await make_proxy(policy, Seams())
        for host in ("a.test", "b.test", "a.test"):
            await exchange(proxy, get(f"http://{host}/"))
        first, *rest = proxy.recent()
        proxy.forget_blocked([first])
        left = proxy.drain_blocked()
        assert [id(record) for record in left] == [id(record) for record in rest]


class TestClose:
    async def test_close_ends_tunnels_idle_and_waiting_clients(self, public):
        proxy, upstream = await public(tcp_echo)
        waiting = socket.socket()
        # The proxy has taken the idle client once later ones have their tunnels.
        async with client(proxy) as (idle, _):
            async with tunnel(proxy) as (first, _), tunnel(proxy) as (second, _):
                waiting.connect(("127.0.0.1", proxy.port))
                waiting.setblocking(False)
                await within(proxy.close())
                await proxy.close()
                assert await ends_once_it_asks(waiting)
                for reader in (first, second, idle):
                    assert await within(reader.read()) == b""
        await within(upstream.closed_by_peer.wait())

    async def test_close_waits_for_a_handler_still_closing_its_socket(
        self, make_proxy, monkeypatch
    ):
        entered = asyncio.Event()

        async def stalled_close(writer):
            writer.close()
            entered.set()
            await asyncio.Event().wait()

        before = asyncio.all_tasks()
        proxy = await make_proxy()
        monkeypatch.setattr(proxy_module, "_close_writer", stalled_close)
        async with client(proxy, b"garbage\r\n\r\n") as (reader, writer):
            writer.write_eof()
            assert b" 400 " in await within(reader.read())
            await within(entered.wait())
            await within(proxy.close())
            assert_no_proxy_tasks(before)


async def ends_once_it_asks(sock: socket.socket) -> bool:
    """Whether a client the proxy never accepted is told the end instead of hanging."""
    loop = asyncio.get_running_loop()
    try:
        await loop.sock_sendall(sock, connect("public.test:443"))
        return await within(loop.sock_recv(sock, 16)) == b""
    except ConnectionError:
        return True
    finally:
        sock.close()
