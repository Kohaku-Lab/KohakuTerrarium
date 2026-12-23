"""The address an entrance answers at."""

from dataclasses import dataclass
from urllib.parse import urlsplit

_DEFAULT_PORTS = {"http": 80, "https": 443}


@dataclass(frozen=True)
class Address:
    """An origin such as ``https://name.example``.

    ``place`` is what paired devices belong to: the origin of a tunnel, or one name for
    the home network, whose addresses change.
    """

    origin: str
    place: str

    @property
    def secure(self) -> bool:
        return self.origin.startswith("https://")

    @property
    def cookie_name(self) -> str:
        """The device cookie; the prefix keeps other sites of the domain from setting it."""
        return "__Host-kt_device" if self.secure else "kt_device"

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
