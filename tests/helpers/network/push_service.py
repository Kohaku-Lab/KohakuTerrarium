"""The push service of a browser maker, and a browser that reads what comes from it.

Written from the side of the receiver (RFC 8291, RFC 8188, RFC 8292), without the code
of the sender.
"""

import base64
import hashlib
import hmac
import json
import queue
from dataclasses import dataclass

from cryptography.hazmat.primitives.asymmetric import ec, utils
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

CURVE = ec.SECP256R1()


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _hmac(key: bytes, data: bytes) -> bytes:
    return hmac.new(key, data, hashlib.sha256).digest()


class Subscription:
    """The keys of one browser and its address at the push service."""

    def __init__(self, name: str, private: str = "", auth: str = "") -> None:
        self.endpoint = f"https://push.example/{name}"
        self._key = (
            ec.derive_private_key(int.from_bytes(unb64(private), "big"), CURVE)
            if private
            else ec.generate_private_key(CURVE)
        )
        self._point = self._key.public_key().public_bytes(
            Encoding.X962, PublicFormat.UncompressedPoint
        )
        self._auth = (
            unb64(auth) if auth else hashlib.sha256(name.encode()).digest()[:16]
        )
        self.keys = {"p256dh": b64(self._point), "auth": b64(self._auth)}

    def read(self, body: bytes) -> bytes:
        """The text of a sealed message; raises when it is not for this browser."""
        salt, size, length = body[:16], int.from_bytes(body[16:20], "big"), body[20]
        sender, record = body[21 : 21 + length], body[21 + length :]
        assert len(body) <= 4096 and len(record) <= size
        point = ec.EllipticCurvePublicKey.from_encoded_point(CURVE, sender)
        shared = self._key.exchange(ec.ECDH(), point)
        info = b"WebPush: info\0" + self._point + sender + b"\1"
        prk = _hmac(salt, _hmac(_hmac(self._auth, shared), info))
        key = _hmac(prk, b"Content-Encoding: aes128gcm\0\1")[:16]
        nonce = _hmac(prk, b"Content-Encoding: nonce\0\1")[:12]
        text, end, rest = AESGCM(key).decrypt(nonce, record, None).rpartition(b"\2")
        assert end and not rest.strip(b"\0")
        return text


def sender_of(authorization: str) -> tuple[str, dict]:
    """The public key and the claims of a VAPID header whose signature is good."""
    scheme, _, fields = authorization.partition(" ")
    assert scheme == "vapid"
    given = dict(part.strip().split("=", 1) for part in fields.split(","))
    head, claims, signature = given["t"].split(".")
    assert json.loads(unb64(head)) == {"typ": "JWT", "alg": "ES256"}
    pair = unb64(signature)
    assert len(pair) == 64
    numbers = (int.from_bytes(half, "big") for half in (pair[:32], pair[32:]))
    key = ec.EllipticCurvePublicKey.from_encoded_point(CURVE, unb64(given["k"]))
    signed = f"{head}.{claims}".encode()
    key.verify(utils.encode_dss_signature(*numbers), signed, ec.ECDSA(SHA256()))
    return given["k"], json.loads(unb64(claims))


@dataclass
class Message:
    path: str
    headers: dict[str, str]
    body: bytes


class PushService:
    """An ASGI app that keeps what it is sent. ``answers`` are the statuses of the next ones."""

    def __init__(self) -> None:
        self._came: queue.Queue[Message] = queue.Queue()
        self.answers: list[int] = []

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "lifespan":
            while True:
                kind = (await receive())["type"]
                await send({"type": f"{kind}.complete"})
                if kind == "lifespan.shutdown":
                    return
        body, more = b"", True
        while more:
            part = await receive()
            body, more = body + part.get("body", b""), part.get("more_body", False)
        headers = {name.decode(): value.decode() for name, value in scope["headers"]}
        status = self.answers.pop(0) if self.answers else 201
        self._came.put(Message(scope["path"], headers, body))
        await send({"type": "http.response.start", "status": status, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    def next(self, timeout: float = 30) -> Message:
        """The next message, once it is here."""
        return self._came.get(timeout=timeout)

    def none_came(self) -> bool:
        return self._came.empty()
