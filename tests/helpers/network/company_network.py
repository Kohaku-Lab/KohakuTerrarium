"""The network of a company on this computer: a proxy that opens each connection.

It answers for every site itself, with certificates of its own authority, so nothing
leaves this computer and no name is looked up.
"""

import base64
import ssl
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from tests.helpers.network.local_http import LocalHTTPServer

_NOW = datetime.now(timezone.utc)


def _certificate(name, key, signer, signs, *extensions):
    made = (
        x509.CertificateBuilder()
        .subject_name(_named(name))
        .issuer_name(_named(signer))
        .serial_number(x509.random_serial_number())
        .public_key(key.public_key())
        .not_valid_before(_NOW - timedelta(minutes=5))
        .not_valid_after(_NOW + timedelta(days=1))
    )
    for extension in extensions:
        made = made.add_extension(extension, critical=False)
    return made.sign(signs, hashes.SHA256())


def _named(name):
    return x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, name)])


class CompanyNetwork:
    """The proxy at :attr:`address`; ``sites`` maps a host and path to what is there.

    ``login`` is ``name:password`` when it wants one, ``closed`` are the hosts it lets
    nobody to, ``crawls`` the bytes a second of those that are slow, ``under_way`` what
    such a one has begun to send and is not through with, ``shown`` are the pages that it
    shows with a 403 in place of a host, and ``asked`` lists the hosts that a connection
    was asked for, and ``broke`` how those ended that broke off.
    """

    def __init__(self, folder: Path, sites: dict[str, bytes], login: str = "") -> None:
        self.sites, self.login = sites, login
        self.closed: set[str] = set()
        self.crawls: dict[str, int] = {}
        self.under_way: set[str] = set()
        self.shown: dict[str, bytes] = {}
        self.asked: list[str] = []
        self.broke: list[str] = []
        self.authority = folder / "company.crt"
        self._context = self._certified(folder)
        self._server = LocalHTTPServer(("127.0.0.1", 0), self._handler())
        self._server.daemon_threads = True
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    @property
    def address(self) -> str:
        return f"127.0.0.1:{self._server.server_address[1]}"

    def end(self) -> None:
        self._server.shutdown()
        self._server.server_close()

    def _certified(self, folder: Path) -> ssl.SSLContext:
        """As companies make them: not all that the strict check of Python wants."""
        root, own = (ec.generate_private_key(ec.SECP256R1()) for _ in range(2))
        authority = x509.BasicConstraints(ca=True, path_length=None)
        names = {site.partition("/")[0] for site in self.sites}
        hosts = x509.SubjectAlternativeName([x509.DNSName(n) for n in sorted(names)])
        pem = serialization.Encoding.PEM
        self.authority.write_bytes(
            _certificate("Company", root, "Company", root, authority).public_bytes(pem)
        )
        chain = folder / "site.pem"
        chain.write_bytes(
            own.private_bytes(
                pem,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
            + _certificate("site", own, "Company", root, hosts).public_bytes(pem)
        )
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(chain)
        return context

    def _handler(self) -> type[BaseHTTPRequestHandler]:
        network = self

        class Handler(BaseHTTPRequestHandler):
            host = ""

            def do_CONNECT(self):
                self.host = self.path.partition(":")[0]
                network.asked.append(self.host)
                given = self.headers.get("Proxy-Authorization", "").partition(" ")[2]
                if network.login and base64.b64decode(given) != network.login.encode():
                    return self._no(407, ("Proxy-Authenticate", "Basic"))
                if self.host in network.closed:
                    return self._no(403)
                self.send_response(200)
                self.end_headers()
                try:
                    self.connection = network._context.wrap_socket(
                        self.connection, server_side=True
                    )
                    self.setup_again()
                    self.handle_one_request()
                except OSError as error:
                    network.broke.append(f"{self.host}: {error!r}")
                self.close_connection = True

            def setup_again(self):
                self.rfile = self.connection.makefile("rb")
                self.wfile = self.connection.makefile("wb", buffering=0)

            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length", 0)))
                self.do_GET()

            def do_GET(self):
                found = network.sites.get(f"{self.host}{self.path.partition('?')[0]}")
                status = 404 if found is None else 200
                if self.host in network.shown:
                    status, found = 403, network.shown[self.host]
                begin = (
                    self.headers.get("Range", "").partition("=")[2].partition("-")[0]
                )
                if status == 200 and begin:
                    status, found = 206, found[int(begin) :]
                self.send_response(status)
                if status == 403:
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(found or b"")))
                self.send_header("Connection", "close")
                self.end_headers()
                crawl = network.crawls.get(self.host)
                step = crawl // 50 if crawl else len(found or b"") or 1
                for at in range(0, len(found or b""), step):
                    self.wfile.write(found[at : at + step])
                    if crawl:
                        network.under_way.add(f"{self.host}{self.path}")
                        time.sleep(0.02)
                network.under_way.discard(f"{self.host}{self.path}")

            def _no(self, status, *headers):
                self.send_response(status)
                for name, value in headers:
                    self.send_header(name, value)
                self.send_header("Content-Length", "0")
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True

            def log_message(self, *_):
                pass

        return Handler


__all__ = ["CompanyNetwork"]
