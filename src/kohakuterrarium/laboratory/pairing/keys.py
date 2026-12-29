"""The key pairs of a machine and of its host, as text, and what they sign."""

import base64
import json
from pathlib import Path

from kohakuterrarium.utils.deferred import load
from kohakuterrarium.utils.file.private import write_private_text

_ED25519 = "cryptography.hazmat.primitives.asymmetric.ed25519"
_BYTES = 32
# The two ends of a line; a signature of one is never good as one of the other.
HOST, MACHINE = "host", "machine"
# A machine that ends its pairing.
LEAVING = "leaving"
# A machine that joins anew and had this key at the same host before.
EARLIER = "earlier"


def new_key() -> str:
    """The private half of a new pair."""
    return _text(load(f"{_ED25519}:Ed25519PrivateKey").generate().private_bytes_raw())


def public_of(key: str) -> str:
    """The half that others may know."""
    return _text(_private(key).public_key().public_bytes_raw())


def is_public_key(text: str) -> bool:
    """Whether ``text`` can be the public half of a pair."""
    try:
        return len(_bytes(text)) == _BYTES
    except ValueError:
        return False


def sign(key: str, side: str, *said: str) -> str:
    """The signature of ``side`` below what both ends of a line said."""
    return _text(_private(key).sign(_letter(side, said)))


def is_signed(public: str, signature: str, side: str, *said: str) -> bool:
    """Whether the owner of ``public`` made ``signature`` below the same words."""
    try:
        known = load(f"{_ED25519}:Ed25519PublicKey").from_public_bytes(_bytes(public))
        known.verify(_bytes(signature), _letter(side, said))
    except (ValueError, load("cryptography.exceptions:InvalidSignature")):
        return False
    return True


def kept_key(path: Path) -> str:
    """The private key in ``path``, made at the first use. Requires blocking."""
    text = path.read_text(encoding="utf-8").strip() if path.is_file() else ""
    if not text:
        text = new_key()
        path.parent.mkdir(parents=True, exist_ok=True)
        write_private_text(path, text + "\n")
    return text


def _private(key: str):
    return load(f"{_ED25519}:Ed25519PrivateKey").from_private_bytes(_bytes(key))


def _letter(side: str, said: tuple[str, ...]) -> bytes:
    return json.dumps(["kohakuterrarium pairing", 1, side, *said]).encode()


def _text(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _bytes(text: str) -> bytes:
    padded = text.encode() + b"=" * (-len(text) % 4)
    return base64.b64decode(padded, altchars=b"-_", validate=True)


__all__ = [
    "EARLIER",
    "HOST",
    "LEAVING",
    "MACHINE",
    "is_public_key",
    "is_signed",
    "kept_key",
    "new_key",
    "public_of",
    "sign",
]
