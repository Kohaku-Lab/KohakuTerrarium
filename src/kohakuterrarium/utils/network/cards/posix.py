"""The network cards as Linux and macOS list them."""

import ctypes
import socket
import sys
from collections.abc import Iterator
from pathlib import Path

from kohakuterrarium.utils.network.cards.card import Card

_UP, _LOOPBACK, _POINT_TO_POINT, _RUNNING = 0x1, 0x8, 0x10, 0x40
_ROUTES = Path("/proc/net/route")
_DEVICES = Path("/sys/class/net")
# macOS: a socket that uses one card alone.
_IP_BOUND_IF = 25


class _Entry(ctypes.Structure):
    """``struct ifaddrs`` as far as it is read."""


_Entry._fields_ = [
    ("next", ctypes.POINTER(_Entry)),
    ("name", ctypes.c_char_p),
    ("flags", ctypes.c_uint),
    ("address", ctypes.c_void_p),
]


def cards() -> list[Card]:
    """Every IPv4 address of a connected card but the loopback ones.

    Raises ``OSError`` when the system does not list them.
    """
    is_mac = sys.platform == "darwin"
    with_gateway = set() if is_mac else _cards_with_gateway()
    return [
        Card(
            address,
            is_tunnel=bool(flags & _POINT_TO_POINT),
            has_gateway=_has_way_out(name) if is_mac else name in with_gateway,
            is_hardware=name.startswith("en") if is_mac else _is_hardware(name),
        )
        for name, flags, address in _addresses(is_mac)
        if flags & _UP and flags & _RUNNING and not flags & _LOOPBACK
    ]


def _addresses(is_mac: bool) -> Iterator[tuple[str, int, str]]:
    library = ctypes.CDLL(None, use_errno=True)
    library.freeifaddrs.argtypes = [ctypes.c_void_p]
    library.freeifaddrs.restype = None
    first = ctypes.POINTER(_Entry)()
    if library.getifaddrs(ctypes.byref(first)):
        raise OSError(ctypes.get_errno(), "getifaddrs")
    try:
        entry = first
        while entry:
            now = entry.contents
            if now.address:
                raw = ctypes.string_at(now.address, 8)
                # macOS puts the length of the address before its family.
                family = raw[1] if is_mac else int.from_bytes(raw[:2], sys.byteorder)
                if family == socket.AF_INET:
                    name = now.name.decode("utf-8", "replace")
                    yield name, now.flags, socket.inet_ntoa(raw[4:])
            entry = now.next
    finally:
        library.freeifaddrs(first)


def _cards_with_gateway() -> set[str]:
    """Linux: the cards a default route goes over."""
    try:
        rows = _ROUTES.read_text(encoding="ascii").splitlines()[1:]
    except OSError:
        return set()
    routes = [row.split() for row in rows]
    # Name, destination, gateway, flags, three counters, mask.
    return {
        route[0]
        for route in routes
        if int(route[1], 16) == int(route[7], 16) == 0 and int(route[2], 16)
    }


def _is_hardware(name: str) -> bool:
    """Linux: whether a card is a device or lies on one, as a bridge does."""
    card = _DEVICES / name
    try:
        return (card / "device").exists() or any(card.glob("lower_*/device"))
    except OSError:
        return False


def _has_way_out(name: str) -> bool:
    """macOS: whether a card alone leads to the internet; nothing is sent."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            index = socket.if_nametoindex(name)
            sock.setsockopt(socket.IPPROTO_IP, _IP_BOUND_IF, index)
            sock.connect(("192.0.2.1", 9))
        except OSError:
            return False
    return True


__all__ = ["cards"]
