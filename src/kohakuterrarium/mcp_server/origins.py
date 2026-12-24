"""Under which addresses the MCP transport answers."""

from urllib.parse import urlsplit

from mcp.server.transport_security import TransportSecuritySettings


def transport_security(port: int, public_origin: str = "") -> TransportSecuritySettings:
    """Answer on loopback at ``port`` and at ``public_origin``, nowhere else."""
    settings = TransportSecuritySettings()
    answer_at(settings, port, public_origin)
    return settings


def answer_at(
    settings: TransportSecuritySettings, port: int, public_origin: str = ""
) -> None:
    """Make a running transport answer at another public address than before."""
    hosts = [f"127.0.0.1:{port}", f"localhost:{port}"]
    origins = [f"http://127.0.0.1:{port}", f"http://localhost:{port}"]
    if public_origin:
        parsed = urlsplit(public_origin)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "Public origin must be an HTTPS origin without path or credentials"
            )
        if parsed.port in (None, 443):
            host = f"[{parsed.hostname}]" if ":" in parsed.hostname else parsed.hostname
            hosts.extend([host, f"{host}:443"])
            origins.extend([f"https://{host}", f"https://{host}:443"])
        else:
            hosts.append(parsed.netloc.lower())
            origins.append(public_origin)
    settings.allowed_hosts, settings.allowed_origins = hosts, origins


__all__ = ["answer_at", "transport_security"]
