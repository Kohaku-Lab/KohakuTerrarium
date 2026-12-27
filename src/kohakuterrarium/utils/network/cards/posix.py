"""The network cards as Linux and macOS list them."""

import fcntl
import socket
import struct
import sys
from pathlib import Path

from kohakuterrarium.utils.network.cards.card import Card

_IS_MAC = sys.platform == "darwin"
# The requests SIOCGIFFLAGS and SIOCGIFADDR: 16 bytes of name, then the answer.
_ASK_FLAGS = 0xC0206911 if _IS_MAC else 0x8913
_ASK_ADDRESS = 0xC0206921 if _IS_MAC else 0x8915
_REQUEST = struct.Struct("16s24x")
_UP, _LOOPBACK, _POINT_TO_POINT, _RUNNING = 0x1, 0x8, 0x10, 0x40
_ROUTES = Path("/proc/net/route")
_DEVICES = Path("/sys/class/net")
# macOS: a socket that uses one card alone.
_IP_BOUND_IF = 25


def cards() -> list[Card]:
    """The first IPv4 address of every connected card but the loopback ones.

    Raises ``OSError`` when the system does not list them.
    """
    metrics = {} if _IS_MAC else _default_routes()
    found = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        for index, name in socket.if_nameindex():
            asked = _REQUEST.pack(name.encode())
            try:
                answer = fcntl.ioctl(sock, _ASK_FLAGS, asked)
                (flags,) = struct.unpack_from("=H", answer, 16)
                if flags & _LOOPBACK or not (flags & _UP and flags & _RUNNING):
                    continue
                # Family and port come before the address.
                address = fcntl.ioctl(sock, _ASK_ADDRESS, asked)[20:24]
            except OSError:
                continue  # A card without an IPv4 address, or one that just went.
            found.append(
                Card(
                    socket.inet_ntoa(address),
                    is_tunnel=bool(flags & _POINT_TO_POINT),
                    has_gateway=_has_way_out(index) if _IS_MAC else name in metrics,
                    is_hardware=name.startswith("en") if _IS_MAC else _is_device(name),
                    metric=metrics.get(name, 0),
                )
            )
    return found


def _default_routes() -> dict[str, int]:
    """Linux: the cards a default route goes over by a gateway, and its metric."""
    try:
        rows = _ROUTES.read_text(encoding="ascii").splitlines()[1:]
    except OSError:
        return {}
    metrics: dict[str, int] = {}
    for row in rows:
        name, target, gateway, _, _, _, metric, mask, *_ = row.split()
        if int(target, 16) == int(mask, 16) == 0 and int(gateway, 16):
            metrics[name] = min(int(metric), metrics.get(name, int(metric)))
    return metrics


def _is_device(name: str) -> bool:
    """Linux: whether a card is a device or lies on one, as a bridge does."""
    card = _DEVICES / name
    try:
        return (card / "device").exists() or any(card.glob("lower_*/device"))
    except OSError:
        return False


def _has_way_out(index: int) -> bool:
    """macOS: whether a card alone leads to the internet; nothing is sent."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.setsockopt(socket.IPPROTO_IP, _IP_BOUND_IF, index)
            sock.connect(("192.0.2.1", 9))
        except OSError:
            return False
    return True


__all__ = ["cards"]
