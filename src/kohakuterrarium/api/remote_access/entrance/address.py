"""The address an entrance answers at."""

import hashlib
import hmac
from dataclasses import dataclass
from urllib.parse import urlsplit

_DEFAULT_PORTS = {"http": 80, "https": 443}


@dataclass(frozen=True)
class Address:
    """An origin such as ``https://name.example``.

    ``place`` is what paired devices belong to: the origin of a tunnel, or one name for
    the home network, whose addresses change. ``temporary``: it never comes back.
    """

    origin: str
    place: str
    temporary: bool = False

    @property
    def secure(self) -> bool:
        return self.origin.startswith("https://")

    @property
    def cookie_name(self) -> str:
        """The device cookie; the prefix keeps other sites of the domain from setting it."""
        return "__Host-kt_device" if self.secure else "kt_device"

    def cookie_names(self, device_id: str) -> list[str]:
        """Every name a device gets its cookie under, its own last.

        Cookies do not know ports, so at an address without a name of its own each KT of
        the computer needs another one. An earlier app of a phone reads the first only.
        """
        own = [] if self.secure else [f"{self.cookie_name}_{device_id}"]
        return [self.cookie_name, *own]

    def proof(self, key: str, number: str) -> str:
        """The proof of this address for a ``number`` of the app, by a ``key`` both know."""
        said = f"kt-address\n{self.origin}\n{number}".encode("utf-8", "replace")
        return hmac.new(key.encode(), said, hashlib.sha256).hexdigest()

    def is_host(self, host: str) -> bool:
        """Whether a ``Host`` header names this address."""
        mine = urlsplit(self.origin)
        try:
            theirs = urlsplit(f"//{host}")
            port = theirs.port
        except ValueError:
            return False
        default = _DEFAULT_PORTS[mine.scheme]
        return (
            theirs.hostname == mine.hostname
            and (port or default) == (mine.port or default)
            and theirs.username is None
        )


__all__ = ["Address"]
