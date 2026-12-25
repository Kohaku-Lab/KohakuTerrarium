"""``kt admin show-host-qr`` — QR-code rendering of the host URL.

The verb is dispatched from ``admin_cli``; this module owns QR rendering
and the URI helpers decoded by the scanner UI.
"""

import os
import socket
import sys
from urllib.parse import quote, urlparse

from kohakuterrarium.api.auth.config import load_auth_config
from kohakuterrarium.cli.qr_terminal import print_qr
from kohakuterrarium.cli.words import say
from kohakuterrarium.utils.config_dir import with_home


def show_host_qr(url: str) -> int:
    """Render a ``ktconnect://`` URI as a terminal QR.

    The URI encodes ``host_url`` + ``host_token`` so a mobile-app
    user can scan one code instead of typing both.  Format:

        ktconnect://<host>:<port>/?token=<host_token>&scheme=<scheme>

    The mobile client's Add-Host flow understands this scheme and
    pre-populates its form.
    """
    cfg = load_auth_config()
    if not cfg.host_token:
        print(
            say(
                "host_token is not set. Set one with: {command}",
                command=with_home("kt admin set-host-token"),
            ),
            file=sys.stderr,
        )
        return 1

    resolved_url = (url or "").strip() or default_host_url()
    uri = build_ktconnect_uri(resolved_url, cfg.host_token)

    print_qr(uri)
    print(say("Everybody who sees this screen can connect."))
    print()
    print(f"URI: {uri}")
    print(f"URL: {resolved_url}")
    print(say("In KT on the phone: Servers → Add a server → Scan a QR code."))
    return 0


def default_host_url() -> str:
    """Best-effort LAN URL for the host.  Falls back to localhost
    when no LAN interface is detectable — the operator sees an
    obvious 127.0.0.1 link and can pass ``--url`` explicitly to
    fix it."""
    port = int(os.environ.get("KT_SERVE_PORT", "8001"))
    # UDP connect selects the outbound interface without sending application data.
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(("8.8.8.8", 80))
            ip = sock.getsockname()[0]
        finally:
            sock.close()
    except OSError:
        ip = "127.0.0.1"
    return f"http://{ip}:{port}"


def build_ktconnect_uri(host_url: str, host_token: str) -> str:
    """Compose the ``ktconnect://...`` URI scheme.

    Format::

        ktconnect://<authority>/?token=<host_token>&scheme=<scheme>

    where ``<authority>`` is the ``<host>:<port>`` portion of the
    given URL.  The scheme is kept distinct from ``http(s)://`` so
    that scanning the QR into a generic browser doesn't accidentally
    leak the token into the URL bar history; mobile-only handlers
    consume it.
    """
    parsed = urlparse(host_url)
    if not parsed.netloc:
        authority = host_url.lstrip("/")
    else:
        authority = parsed.netloc
    # The custom URI is transport-agnostic, so preserve TLS as a query hint.
    scheme = parsed.scheme or "http"
    token_q = quote(host_token, safe="")
    return f"ktconnect://{authority}/?token={token_q}&scheme={scheme}"


__all__ = ["build_ktconnect_uri", "default_host_url", "show_host_qr"]
