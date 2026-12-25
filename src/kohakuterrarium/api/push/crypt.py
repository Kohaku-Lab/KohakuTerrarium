"""What Web Push asks of a sender: the sealed message (RFC 8291, RFC 8188) and the signature
that names the sender (VAPID, RFC 8292)."""

import base64
import json
import os
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

# What a push service takes at most, and what of it is not text.
MOST_BYTES = 4096
_RECORD = 4096
_SALT, _TAG, _END = 16, 16, b"\x02"
_POINT = 65
MOST_TEXT = MOST_BYTES - (_SALT + 4 + 1 + _POINT) - _TAG - len(_END)
# Texts are filled up to a multiple of this, so that a length tells little.
STEP = 512
# A push service refuses a signature that is good for more than a day.
_GOOD_SECONDS = 12 * 3600


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def unb64(text: str) -> bytes:
    """The bytes of base64url, with or without its padding; ``ValueError`` for others."""
    given = text.rstrip("=")
    return base64.b64decode(given + "=" * (-len(given) % 4), b"-_", validate=True)


def _private(key: str) -> ec.EllipticCurvePrivateKey:
    return ec.derive_private_key(int.from_bytes(unb64(key), "big"), ec.SECP256R1())


def _point(key: ec.EllipticCurvePrivateKey) -> bytes:
    return key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)


def new_key() -> str:
    """A private P-256 key."""
    number = ec.generate_private_key(ec.SECP256R1()).private_numbers().private_value
    return b64(number.to_bytes(32, "big"))


def public_of(private: str) -> str:
    """The public key of ``private``, as a browser wants it (``applicationServerKey``)."""
    return b64(_point(_private(private)))


def check_device(p256dh: str, auth: str) -> None:
    """``ValueError`` when these are not the keys of a subscription."""
    point = unb64(p256dh)
    if len(point) != _POINT or len(unb64(auth)) != 16:
        raise ValueError("not the keys of a subscription")
    ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), point)


def _derived(secret: bytes, salt: bytes, info: bytes, length: int) -> bytes:
    return HKDF(hashes.SHA256(), length, salt, info).derive(secret)


def sealed(
    text: bytes,
    p256dh: str,
    auth: str,
    *,
    step: int = STEP,
    salt: bytes | None = None,
    private: str | None = None,
) -> bytes:
    """``text`` as only the browser with these keys can read it (``aes128gcm``).

    Every message has a ``salt`` and a ``private`` key of its own.
    """
    if len(text) > MOST_TEXT:
        raise ValueError(f"{len(text)} bytes are more than a push message holds")
    salt = os.urandom(_SALT) if salt is None else salt
    sender = _private(private or new_key())
    device = unb64(p256dh)
    shared = sender.exchange(
        ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), device)
    )
    info = b"WebPush: info\x00" + device + _point(sender)
    secret = _derived(shared, unb64(auth), info, 32)
    key = _derived(secret, salt, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _derived(secret, salt, b"Content-Encoding: nonce\x00", 12)
    room = MOST_TEXT - len(text)
    filled = text + _END + bytes(min(-(len(text) + 1) % step, room) if step else 0)
    head = salt + _RECORD.to_bytes(4, "big") + bytes([_POINT]) + _point(sender)
    return head + AESGCM(key).encrypt(nonce, filled, None)


def signed(endpoint: str, private: str, contact: str, now: float) -> str:
    """The ``Authorization`` header for a push service: who sends, and for how long."""
    parts = urlsplit(endpoint)
    claims = {
        "aud": f"{parts.scheme}://{parts.netloc}",
        "exp": int(now) + _GOOD_SECONDS,
        "sub": contact,
    }
    head = {"typ": "JWT", "alg": "ES256"}
    said = ".".join(
        b64(json.dumps(part, separators=(",", ":")).encode()) for part in (head, claims)
    )
    signature = _private(private).sign(said.encode(), ec.ECDSA(hashes.SHA256()))
    pair = b"".join(n.to_bytes(32, "big") for n in decode_dss_signature(signature))
    return f"vapid t={said}.{b64(pair)}, k={public_of(private)}"


__all__ = [
    "MOST_TEXT",
    "b64",
    "check_device",
    "new_key",
    "public_of",
    "sealed",
    "signed",
    "unb64",
]
