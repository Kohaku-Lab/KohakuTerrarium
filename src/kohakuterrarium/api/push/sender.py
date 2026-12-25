"""Hands one message to the push service of a device."""

import time
from dataclasses import dataclass

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.internet_only import NotOnInternetError, pinned
from kohakuterrarium.api.push.devices import PushDevice
from kohakuterrarium.api.push.keys import PushKeys
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.outside.clients import async_client

logger = get_logger(__name__)

httpx = deferred_module("httpx")
sealed = deferred("kohakuterrarium.api.push.crypt:sealed")
signed = deferred("kohakuterrarium.api.push.crypt:signed")

# Whom a push service may turn to about this sender: the project, never the user.
CONTACT = "https://github.com/Kohaku-Lab/KohakuTerrarium"
# So long a push service keeps a message for a device that is off.
KEPT_SECONDS = 24 * 3600
TIMEOUT = 20
_LONGEST_WAIT = 3600
# The device has ended its subscription.
_GONE = (404, 410)
# The signature does not fit: the key is another one, or the clock is wrong.
_NOT_SIGNED = (401, 403)
_LATER = (408, 425, 429)


@dataclass(frozen=True)
class Sent:
    """How it went: ``ok``, ``gone`` (the device is to be forgotten), or the ``trouble``,
    and in how many seconds another try makes sense (None: never)."""

    ok: bool = False
    gone: bool = False
    trouble: str = ""
    again: float | None = None


def _wait_of(answer: "httpx.Response") -> float:
    """What the service asks to wait for."""
    said = answer.headers.get("retry-after", "")
    return min(float(said), _LONGEST_WAIT) if said.isdecimal() else 0.0


def _read(answer: "httpx.Response", *, same_key: bool) -> Sent:
    status = answer.status_code
    if answer.is_success:
        return Sent(ok=True)
    if status in _GONE or (status in _NOT_SIGNED and not same_key):
        return Sent(gone=True, trouble=f"HTTP {status}")
    trouble = f"HTTP {status} {answer.text[:200].strip()}".strip()
    if status in _LATER or status >= 500:
        return Sent(trouble=trouble, again=_wait_of(answer))
    return Sent(trouble=trouble)


class PushSender:
    def __init__(self, keys: PushKeys) -> None:
        self._keys = keys

    async def send(
        self, device: PushDevice, text: bytes, *, topic: str = "", urgent: bool = True
    ) -> Sent:
        """Send ``text`` sealed for ``device``; it takes the place of an undelivered one of
        the same ``topic``."""
        try:
            private = await run_in_io_executor(self._keys.private)
            same_key = device.key == await run_in_io_executor(self._keys.public)
            body = await run_in_io_executor(sealed, text, device.p256dh, device.auth)
            now = time.time()
            proof = await run_in_io_executor(
                signed, device.endpoint, private, CONTACT, now
            )
            request = await pinned(device.endpoint)
        except (ValueError, NotOnInternetError) as exc:
            return Sent(gone=True, trouble=str(exc))
        except OSError as exc:
            return Sent(trouble=str(exc), again=0.0)
        request["headers"] |= {
            "Authorization": proof,
            "Content-Encoding": "aes128gcm",
            "Content-Type": "application/octet-stream",
            "TTL": str(KEPT_SECONDS),
            "Urgency": "high" if urgent else "normal",
            **({"Topic": topic} if topic else {}),
        }
        try:
            async with async_client(timeout=TIMEOUT) as http:
                response = await http.post(content=body, **request)
            answer = _read(response, same_key=same_key)
        except httpx.HTTPError as exc:
            answer = Sent(trouble=str(exc) or type(exc).__name__, again=0.0)
        if not answer.ok:
            logger.info("A push message did not go out", why=answer.trouble)
        return answer


__all__ = ["PushSender", "Sent"]
