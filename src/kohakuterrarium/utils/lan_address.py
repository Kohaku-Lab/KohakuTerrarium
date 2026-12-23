"""The address of this machine on its own network."""

import socket


def lan_address() -> str | None:
    """Return the address other machines on this network reach this one at."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            # Connecting a datagram socket picks the outgoing interface; nothing is sent.
            sock.connect(("192.0.2.1", 9))
            address = sock.getsockname()[0]
        except OSError:
            return None
    return None if address.startswith(("127.", "0.")) else address


__all__ = ["lan_address"]
