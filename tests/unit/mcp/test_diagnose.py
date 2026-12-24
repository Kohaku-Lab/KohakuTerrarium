"""``mcp/diagnose.py``: what a person reads when a connection fails, from the
exceptions the SDK and ``httpx`` really raise, and which certificates are trusted."""

import asyncio
import ssl
import sys
from datetime import datetime, timedelta, timezone
from ipaddress import ip_address
from types import SimpleNamespace

import certifi
import httpx
import pytest

from kohakuterrarium.errors import (
    MCPCommandNotFoundError,
    MCPConnectionError,
    MCPTimeoutError,
)
from kohakuterrarium.mcp import diagnose
from kohakuterrarium.mcp.client import MCPServerConfig
from kohakuterrarium.mcp.diagnose import (
    HandshakeObserver,
    ObservingClient,
    display_url,
    explain_failure,
    explain_timeout,
    leaf_exceptions,
)

if sys.version_info < (3, 11):  # pragma: no cover - CI runs 3.12+
    from exceptiongroup import BaseExceptionGroup, ExceptionGroup

TOKEN = "s3cret-t0ken"
URL = "http://127.0.0.1:9/mcp?key=s3cret-t0ken"


@pytest.mark.parametrize("override", [None, "SSL_CERT_FILE", "SSL_CERT_DIR", "missing"])
async def test_macos_trust_selection(monkeypatch, override):
    monkeypatch.setattr(diagnose, "sys", SimpleNamespace(platform="darwin"))
    selected = []

    def system_context(protocol):
        selected.append(protocol)
        return ssl.create_default_context()

    monkeypatch.setattr(
        diagnose,
        "truststore",
        None if override == "missing" else SimpleNamespace(SSLContext=system_context),
    )
    for name in ("SSL_CERT_FILE", "SSL_CERT_DIR"):
        monkeypatch.delenv(name, raising=False)
    if override == "SSL_CERT_FILE":
        monkeypatch.setenv(override, certifi.where())
    if override == "SSL_CERT_DIR":
        monkeypatch.setenv(override, ".")
    async with HandshakeObserver("streamable_http").client_factory():
        assert selected == ([] if override else [ssl.PROTOCOL_TLS_CLIENT])


@pytest.mark.parametrize("hostname_matches", [True, False])
async def test_mcp_tls_verification(tmp_path, monkeypatch, hostname_matches):
    pytest.importorskip("cryptography")
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "KT test")])
    now = datetime.now(timezone.utc)
    address = "127.0.0.1" if hostname_matches else "127.0.0.2"
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .serial_number(x509.random_serial_number())
        .public_key(key.public_key())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ip_address(address))]),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    ca = tmp_path / "cert.pem"
    ca.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    private = tmp_path / "key.pem"
    private.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(ca, private)

    async def reply(reader, writer):
        await reader.readuntil(b"\r\n\r\n")
        writer.write(b"HTTP/1.1 204 No Content\r\nConnection: close\r\n\r\n")
        await writer.drain()
        writer.close()

    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.delenv("SSL_CERT_FILE", raising=False)
    monkeypatch.delenv("SSL_CERT_DIR", raising=False)
    async with await asyncio.start_server(reply, "127.0.0.1", 0, ssl=ctx) as srv:
        url = f"https://127.0.0.1:{srv.sockets[0].getsockname()[1]}/mcp"
        async with HandshakeObserver("streamable_http").client_factory() as client:
            with pytest.raises(httpx.ConnectError) as caught:
                await client.post(url)
            assert diagnose._is_tls(caught.value)
        monkeypatch.setenv("SSL_CERT_FILE", str(ca))
        async with HandshakeObserver("streamable_http").client_factory() as client:
            if hostname_matches:
                assert (await client.post(url)).status_code == 204
            else:
                with pytest.raises(httpx.ConnectError, match="IP address mismatch"):
                    await client.post(url)


class McpError(Exception):
    """Named like the SDK's error, by which it is recognised."""


def _remote(transport="streamable_http", url=URL):
    return MCPServerConfig(
        name="sandbox",
        transport=transport,
        url=url,
        headers={"Authorization": f"Bearer {TOKEN}"},
    )


def _observed(outcome, *, transport="streamable_http", method="POST"):
    """An observer that saw one request end with a status or an exception."""
    observer = HandshakeObserver(transport)
    request = httpx.Request(method, URL)
    if isinstance(outcome, int):
        observer.record_response(request, httpx.Response(outcome, request=request))
    else:
        observer.record_error(request, outcome)
    return observer


def test_the_causes_of_a_nested_group_without_its_cancellations():
    a, b, cancelled = ValueError("a"), KeyError("b"), asyncio.CancelledError()
    group = BaseExceptionGroup("outer", [ExceptionGroup("inner", [a]), cancelled, b])
    assert leaf_exceptions(group) == [a, b]
    assert leaf_exceptions(a) == [a]
    assert leaf_exceptions(BaseExceptionGroup("g", [cancelled])) == [cancelled]


@pytest.mark.parametrize(
    ("url", "shown"),
    [
        (
            "https://user:pw@example.com:8443/mcp?token=abc#frag",
            "https://example.com:8443/mcp",
        ),
        ("http://user:pw@[::1]:8000/mcp", "http://[::1]:8000/mcp"),
        ("", ""),
    ],
)
def test_a_shown_url_has_no_query_and_no_credentials(url, shown):
    assert display_url(url) == shown


@pytest.mark.parametrize(
    ("status", "transport", "said"),
    [
        (401, "streamable_http", ("401 Unauthorized", "; check the headers/token")),
        (403, "streamable_http", ("403 Forbidden", "; check the headers/token")),
        (404, "streamable_http", ("404 Not Found", "; check the URL path")),
        (500, "streamable_http", ("500 Internal Server Error", "; server error")),
        (503, "sse", ("503 Service Unavailable", "; server error")),
        (400, "streamable_http", ("400 Bad Request", "")),
        (400, "sse", ("400 Bad Request", "; the server may speak streamable HTTP")),
        (405, "http", ("405 Method Not Allowed", "; the server may speak streamable")),
    ],
)
def test_a_status_names_server_url_and_hint(status, transport, said):
    error = explain_failure(
        _remote(transport),
        RuntimeError("opaque"),
        _observed(status, transport=transport),
        timeout=20,
    )
    assert isinstance(error, MCPConnectionError)
    assert error.status == status
    phrase, hint = said
    message = f"MCP server sandbox: HTTP {phrase} from http://127.0.0.1:9/mcp"
    assert str(error).startswith(message + hint)
    assert (str(error) == message) is not bool(hint)
    assert TOKEN not in str(error)


def _status_error():
    request = httpx.Request("POST", URL)
    response = httpx.Response(401, request=request)
    return httpx.HTTPStatusError("401", request=request, response=response)


def _tls_error():
    error = httpx.ConnectError("handshake failed")
    error.__cause__ = ssl.SSLCertVerificationError("certificate verify failed")
    return error


@pytest.mark.parametrize(
    ("cause", "observer", "kind", "said"),
    [
        (
            ExceptionGroup("g", [_status_error()]),
            None,
            MCPConnectionError,
            "HTTP 401 Unauthorized from http://127.0.0.1:9/mcp; "
            "check the headers/token",
        ),
        (
            ExceptionGroup("g", [httpx.ConnectError("All attempts failed")]),
            None,
            MCPConnectionError,
            "cannot connect to http://127.0.0.1:9/mcp: All attempts failed",
        ),
        (
            RuntimeError("opaque"),
            httpx.ConnectError("Connection refused"),
            MCPConnectionError,
            "cannot connect to http://127.0.0.1:9/mcp: Connection refused",
        ),
        (
            _tls_error(),
            None,
            MCPConnectionError,
            "TLS handshake with http://127.0.0.1:9/mcp failed: handshake failed",
        ),
        (
            httpx.ReadTimeout("read timed out"),
            None,
            MCPTimeoutError,
            "timed out talking to http://127.0.0.1:9/mcp: read timed out",
        ),
        (
            McpError("Session terminated"),
            None,
            MCPConnectionError,
            "http://127.0.0.1:9/mcp ended the session (Session terminated); "
            "check the URL path (for example /mcp)",
        ),
        (
            RuntimeError("transport exploded"),
            None,
            MCPConnectionError,
            "RuntimeError: transport exploded",
        ),
    ],
    ids=["status", "connect", "observed", "tls", "timeout", "terminated", "unknown"],
)
def test_the_root_cause_is_named(cause, observer, kind, said):
    observer = observer and _observed(observer)
    error = explain_failure(_remote(), cause, observer, timeout=20)
    assert type(error) is kind
    assert str(error) == f"MCP server sandbox: {said}"
    assert explain_failure(_remote(), error, None, timeout=20) is error


@pytest.mark.parametrize(
    ("cause", "kind", "said"),
    [
        (
            FileNotFoundError(2, "nope"),
            MCPCommandNotFoundError,
            "command not found: no-such-program",
        ),
        (
            McpError("Connection closed"),
            MCPConnectionError,
            "the server process exited before the handshake finished "
            "(Connection closed); run no-such-program by hand to see its error",
        ),
    ],
    ids=["missing", "exited"],
)
def test_a_program_that_does_not_start_is_named_without_its_arguments(
    cause, kind, said
):
    config = MCPServerConfig(name="fs", command="no-such-program", args=["-k", TOKEN])
    error = explain_failure(config, cause, None, timeout=20)
    assert type(error) is kind
    assert str(error) == f"MCP server fs: {said}"


@pytest.mark.parametrize(
    ("observer", "said"),
    [
        (_observed, "last HTTP response was 200 OK for POST http://127.0.0.1:9/mcp"),
        (None, "no HTTP response from http://127.0.0.1:9/mcp"),
    ],
    ids=["answered", "silent"],
)
def test_a_timeout_tells_the_last_answer(observer, said):
    observer = observer(200) if observer else HandshakeObserver("streamable_http")
    error = explain_timeout(_remote(), observer, 2.5)
    assert isinstance(error, TimeoutError)
    assert str(error) == f"MCP server sandbox: timed out after 2.5s; {said}"


@pytest.mark.parametrize(
    ("transport", "requests", "failed", "last"),
    [
        ("streamable_http", [("POST", 401)], 401, 401),
        ("streamable_http", [("GET", 405), ("DELETE", 404)], None, 404),
        ("streamable_http", [("POST", 307), ("POST", 202)], None, 202),
        ("sse", [("GET", 400), ("POST", 500)], 400, 500),
    ],
    ids=["post", "optional requests", "no error", "first of two"],
)
async def test_which_answers_end_a_handshake(transport, requests, failed, last):
    observer = HandshakeObserver(transport)
    answers = iter([status for _, status in requests])
    answer = httpx.MockTransport(lambda request: httpx.Response(next(answers)))
    async with ObservingClient(observer, transport=answer) as client:
        for method, _ in requests:
            await client.request(method, URL)
    assert observer.failed.is_set() is (failed is not None)
    assert (observer.failure and observer.failure.status) == failed
    assert observer.last.status == last


async def test_a_refused_request_ends_a_handshake_only_while_it_lasts():
    def refuse(request):
        raise httpx.ConnectError("Connection refused", request=request)

    for lasts in (True, False):
        observer = HandshakeObserver("streamable_http")
        if not lasts:
            observer.disarm()
        transport = httpx.MockTransport(refuse)
        async with ObservingClient(observer, transport=transport) as client:
            with pytest.raises(httpx.ConnectError):
                await client.post(URL)
        assert observer.failed.is_set() is lasts
        assert isinstance(observer.last.error, httpx.ConnectError)


async def test_the_sdk_may_choose_the_time_limits_of_its_client():
    observer = HandshakeObserver("sse")
    client = observer.client_factory(
        headers={"Authorization": "Bearer x"}, timeout=httpx.Timeout(5, read=7)
    )
    assert client.headers["Authorization"] == "Bearer x"
    assert client.timeout.read == 7
    assert observer.client_factory().timeout.read == 300
