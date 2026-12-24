"""Which certificates the connections of a KT process accept on Windows."""

import os
import ssl
import sys


def windows_context() -> type[ssl.SSLContext] | None:
    """The kind of context with which Windows checks a server, where that is wanted.

    A new Windows holds few root certificates and fetches the others when it checks
    itself; Python alone reads only those already there. ``SSL_CERT_FILE`` and
    ``SSL_CERT_DIR`` keep their meaning.
    """
    if sys.platform != "win32":
        return None
    if os.environ.get("SSL_CERT_FILE") or os.environ.get("SSL_CERT_DIR"):
        return None
    try:
        import truststore  # noqa: PLC0415 - a runtime may lack it
    except ImportError:
        return None
    return truststore.SSLContext


_python_context = ssl.create_default_context


def _default_context(
    purpose: ssl.Purpose = ssl.Purpose.SERVER_AUTH, **given
) -> ssl.SSLContext:
    """As Python makes it, unless it is for a client that names no certificates."""
    kind = windows_context() if purpose == ssl.Purpose.SERVER_AUTH else None
    if kind is None or any(given.values()):
        return _python_context(purpose, **given)
    return kind(ssl.PROTOCOL_TLS_CLIENT)


def trust_as_windows_does() -> None:
    """Let Windows check the servers this process connects to with default settings."""
    if windows_context() is not None:
        ssl.create_default_context = _default_context
        # What urllib and http.client call.
        ssl._create_default_https_context = _default_context


__all__ = ["trust_as_windows_does", "windows_context"]
