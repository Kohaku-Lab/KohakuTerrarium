"""Which certificates the connections of KT accept: those that the system accepts."""

import importlib.util
import os
import re
import ssl
import sys
from pathlib import Path
from typing import Any

_NAMED = ("SSL_CERT_FILE", "SSL_CERT_DIR")
# Conda marks with this that it set the variable itself, to the public ones here. The
# mark stays when the user names other ones.
_BY_CONDA = "__CONDA_OPENSSL_{name}_SET"
_OF_CONDA = re.compile(r"[\\/]ssl[\\/](cacert\.pem|certs)$")
# Where Linux systems keep the certificates of the system in one file.
_BUNDLES = (
    "/etc/ssl/certs/ca-certificates.crt",
    "/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem",
    "/etc/pki/tls/certs/ca-bundle.crt",
    "/etc/ssl/ca-bundle.pem",
    "/etc/ssl/cert.pem",
)

_python_context = ssl.create_default_context


def named_file() -> str:
    """The file of certificates that the user named for every program, or ``""``."""
    return _named("SSL_CERT_FILE")


def unusable_file() -> str:
    """Why no certificate can come from the file that the user named, or ``""``."""
    file = named_file()
    if not file:
        return ""
    if not os.path.isfile(file):
        return f"SSL_CERT_FILE names a file that is not there: {file}"
    try:
        ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT).load_verify_locations(file)
    except (OSError, ssl.SSLError):
        return f"SSL_CERT_FILE names a file without a certificate in PEM form: {file}"
    return ""


def _named(variable: str) -> str:
    marker = _BY_CONDA.format(name=variable.removeprefix("SSL_"))
    value = os.environ.get(variable, "")
    return "" if os.environ.get(marker) and _OF_CONDA.search(value) else value


def system_file() -> str:
    """The certificates of a Linux system in one file, or ``""``."""
    if not sys.platform.startswith("linux"):
        return ""
    return next((file for file in _BUNDLES if os.path.isfile(file)), "")


def trusted() -> ssl.SSLContext:
    """A context for a client: the certificates of the system and the public ones.

    ``SSL_CERT_FILE`` and ``SSL_CERT_DIR`` keep their meaning: only those then.
    """
    named = any(map(_named, _NAMED))
    public = "" if named else _public_file()
    # Python reads neither the keychain of macOS nor, without a list of public ones,
    # what Windows fetches at the first use.
    if not named and (sys.platform == "darwin" or sys.platform == "win32"):
        kind = _checked_by_system()
        if kind is not None and (sys.platform == "darwin" or not public):
            return kind(ssl.PROTOCOL_TLS_CLIENT)
    context = _python_context()
    for file in () if named else (system_file(), public):
        if file:
            _add(context, file)
    # A certificate that a company made often lacks what the strict check asks for.
    context.verify_flags &= ~getattr(ssl, "VERIFY_X509_STRICT", 0)
    return context


def _add(context: ssl.SSLContext, file: str) -> None:
    try:
        context.load_verify_locations(file)
    except (OSError, ssl.SSLError):
        return


def _checked_by_system() -> type[ssl.SSLContext] | None:
    try:
        import truststore  # noqa: PLC0415 - a runtime may lack it
    except ImportError:
        return None
    return truststore.SSLContext


def _public_file() -> str:
    found = importlib.util.find_spec("certifi")
    if found is None or not found.origin:
        return ""
    file = Path(found.origin).with_name("cacert.pem")
    return str(file) if file.is_file() else ""


def _default_context(
    purpose: ssl.Purpose = ssl.Purpose.SERVER_AUTH,
    *,
    cafile: Any = None,
    capath: Any = None,
    cadata: Any = None,
) -> ssl.SSLContext:
    """As Python makes it, unless it is for a client that names no certificates.

    Many libraries name the public ones, which counts as none.
    """
    public = cafile is not None and Path(cafile).parent.name == "certifi"
    if purpose != ssl.Purpose.SERVER_AUTH or capath or cadata or cafile and not public:
        return _python_context(purpose, cafile=cafile, capath=capath, cadata=cadata)
    return trusted()


def trust_as_the_system_does() -> None:
    """Let every library of this process accept what :func:`trusted` accepts."""
    ssl.create_default_context = _default_context
    # What urllib and http.client call.
    ssl._create_default_https_context = _default_context


__all__ = [
    "named_file",
    "system_file",
    "trust_as_the_system_does",
    "trusted",
    "unusable_file",
]
