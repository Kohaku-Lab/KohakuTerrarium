"""What a computer that joins shows of the time it was a machine of the same host before.

An id alone proves nothing: every host that a computer goes to hears some. A pairing is
proven by its key. The ids of workers go as marks, good for one code and one new key,
which only a host that knows the id can read.
"""

import hashlib
import hmac
from collections.abc import Collection, Iterable
from contextlib import suppress
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.laboratory.pairing.joined import Joined
from kohakuterrarium.laboratory.pairing.keys import EARLIER, is_signed, sign

# So many fit into the short body that a host reads of a stranger.
_MOST_PAIRINGS = 8
_MOST_WORKERS = 10
_MARK_SIGNS = 16


def shown_of(
    code: str,
    key: str,
    before: Iterable[Joined],
    computers: Iterable[str],
    again: Iterable[str],
) -> dict[str, Any]:
    """What goes to a host with ``code`` and the public ``key`` of the new pairing:
    proofs of the pairings ``before``, and marks of the workers of this computer."""
    proofs = {}
    for one in list(before)[:_MOST_PAIRINGS]:
        # A key that was damaged on the disk proves nothing.
        with suppress(ValueError):
            proofs[one.id] = sign(one.key, EARLIER, one.host_key, one.id, code, key)
    return {
        "proofs": proofs,
        "computer_marks": _marks(code, key, computers),
        "again_marks": _marks(code, key, again),
    }


@dataclass(frozen=True)
class Earlier:
    """What a machine showed; without anything it is a new one."""

    code: str = ""
    key: str = ""
    proofs: dict[str, str] = field(default_factory=dict)
    computers: frozenset[str] = frozenset()
    again: frozenset[str] = frozenset()

    def had(self, pairing: str, public: str, host_key: str) -> bool:
        """Whether it has the key of a pairing with the host of the public ``host_key``."""
        signature = self.proofs.get(pairing)
        said = host_key, pairing, self.code, self.key
        return signature is not None and is_signed(public, signature, EARLIER, *said)

    def goes_on_as(self, computer: str) -> bool:
        """Whether it says that it goes on as the worker with this id."""
        return bool(computer) and _mark(self.code, self.key, computer) in self.again

    def computers_of(self, known: Collection[str]) -> list[str]:
        """Those of the ``known`` ids that it says are of its workers."""
        mine = {one for one in known if one}
        return sorted(
            one for one in mine if _mark(self.code, self.key, one) in self.computers
        )


def read_earlier(body: dict[str, Any]) -> Earlier:
    """What stands in the ``body`` that a machine sent with its code."""
    proofs = body.get("proofs")
    pairs = list(proofs.items())[:_MOST_PAIRINGS] if isinstance(proofs, dict) else []
    return Earlier(
        str(body.get("code", "")),
        str(body.get("key", "")),
        {pairing: str(signature) for pairing, signature in pairs},
        _words(body.get("computer_marks")),
        _words(body.get("again_marks")),
    )


def _words(given: Any) -> frozenset[str]:
    return frozenset(map(str, given)) if isinstance(given, list) else frozenset()


def _marks(code: str, key: str, computers: Iterable[str]) -> list[str]:
    return [_mark(code, key, one) for one in list(computers)[:_MOST_WORKERS]]


def _mark(code: str, key: str, computer: str) -> str:
    said = "\n".join((code, key, computer)).encode("utf-8", "replace")
    return hmac.new(b"kohakuterrarium worker", said, hashlib.sha256).hexdigest()[
        :_MARK_SIGNS
    ]


__all__ = ["Earlier", "read_earlier", "shown_of"]
