"""The network cards as Windows lists them."""

import ctypes
import ipaddress
import socket
from collections.abc import Iterator

from kohakuterrarium.utils.network.cards.card import Card

# Without anycast, multicast and name servers, with gateways.
_FLAGS = 0x02 | 0x04 | 0x08 | 0x80
_TOO_SMALL = 111
_FIRST_SIZE = 16 * 1024
_UP = 1
_LOOPBACK = 24
# Dial-up connections (PPP) and encapsulating tunnels.
_TUNNEL_TYPES = frozenset({23, 131})


class _SocketAddress(ctypes.Structure):
    _fields_ = [("place", ctypes.c_void_p), ("size", ctypes.c_int)]


class _Address(ctypes.Structure):
    """The common start of ``IP_ADAPTER_UNICAST_ADDRESS`` and ``..._GATEWAY_ADDRESS``."""


_Address._fields_ = [
    ("size", ctypes.c_uint32),
    ("flags", ctypes.c_uint32),
    ("next", ctypes.POINTER(_Address)),
    ("address", _SocketAddress),
]


class _OwnAddress(ctypes.Structure):
    """``IP_ADAPTER_UNICAST_ADDRESS``."""

    _fields_ = [
        ("start", _Address),
        ("origins_and_state", ctypes.c_int * 3),
        ("lifetimes", ctypes.c_uint32 * 3),
        ("prefix_length", ctypes.c_uint8),
    ]


class _Adapter(ctypes.Structure):
    """``IP_ADAPTER_ADDRESSES`` as far as it is read."""


_Adapter._fields_ = [
    ("size", ctypes.c_uint32),
    ("index", ctypes.c_uint32),
    ("next", ctypes.POINTER(_Adapter)),
    ("name", ctypes.c_void_p),
    ("addresses", ctypes.POINTER(_Address)),
    ("anycast_multicast_names", ctypes.c_void_p * 3),
    ("suffix_description_label", ctypes.c_void_p * 3),
    ("hardware_address", ctypes.c_uint8 * 8),
    ("hardware_address_length", ctypes.c_uint32),
    ("flags", ctypes.c_uint32),
    ("mtu", ctypes.c_uint32),
    ("kind", ctypes.c_uint32),
    ("status", ctypes.c_int),
    ("index_v6", ctypes.c_uint32),
    ("zones", ctypes.c_uint32 * 16),
    ("prefixes", ctypes.c_void_p),
    ("speeds", ctypes.c_uint64 * 2),
    ("name_services", ctypes.c_void_p),
    ("gateways", ctypes.POINTER(_Address)),
    ("metric", ctypes.c_uint32),
]


class _Interface(ctypes.Structure):
    """``MIB_IF_ROW2``; the lowest bit of ``flags`` says "hardware"."""

    _fields_ = [
        ("luid", ctypes.c_uint64),
        ("index", ctypes.c_uint32),
        ("guid", ctypes.c_uint8 * 16),
        ("names", ctypes.c_uint16 * (2 * 257)),
        ("hardware_address_length", ctypes.c_uint32),
        ("hardware_addresses", ctypes.c_uint8 * 64),
        ("mtu_and_kinds", ctypes.c_uint32 * 7),
        ("flags", ctypes.c_uint8),
        ("rest", ctypes.c_uint64 * 24),
    ]


def cards() -> list[Card]:
    """Every IPv4 address of a connected card but the loopback ones.

    Raises ``OSError`` when Windows does not list them.
    """
    library = ctypes.WinDLL("iphlpapi")
    size = ctypes.c_uint32(_FIRST_SIZE)
    result = _TOO_SMALL
    while result == _TOO_SMALL:
        room = ctypes.create_string_buffer(size.value)
        result = library.GetAdaptersAddresses(
            socket.AF_INET, _FLAGS, None, room, ctypes.byref(size)
        )
    if result:
        raise ctypes.WinError(result)
    found = []
    adapters = ctypes.cast(room, ctypes.POINTER(_Adapter))
    for adapter in _each(adapters):
        if adapter.status == _UP and adapter.kind != _LOOPBACK:
            found += _cards_of(adapter, _is_hardware(library, adapter.index))
    return found


def _cards_of(adapter: _Adapter, is_hardware: bool) -> Iterator[Card]:
    gateways = [_ipv4(entry) for entry in _each(adapter.gateways)]
    is_tunnel = adapter.kind in _TUNNEL_TYPES or not adapter.hardware_address_length
    for entry in _each(adapter.addresses):
        own = ctypes.cast(ctypes.pointer(entry), ctypes.POINTER(_OwnAddress)).contents
        address = _ipv4(entry)
        network = ipaddress.ip_network((address, own.prefix_length), strict=False)
        yield Card(
            str(address),
            is_tunnel=is_tunnel,
            # Some virtual networks name a gateway that is not on them.
            has_gateway=any(gateway in network for gateway in gateways),
            is_hardware=is_hardware,
            metric=adapter.metric,
        )


def _is_hardware(library: "ctypes.WinDLL", index: int) -> bool:
    row = _Interface(index=index)
    return library.GetIfEntry2(ctypes.byref(row)) == 0 and bool(row.flags & 1)


def _each(entry) -> Iterator[ctypes.Structure]:
    """The entries of a linked list of Windows, each of which begins with its size."""
    while entry:
        now = entry.contents
        if now.size < ctypes.sizeof(now):
            raise OSError("An entry of a network card is shorter than expected")
        yield now
        entry = now.next


def _ipv4(entry: _Address) -> ipaddress.IPv4Address:
    # Family and port come first, two bytes each.
    return ipaddress.IPv4Address(ctypes.string_at(entry.address.place + 4, 4))


__all__ = ["cards"]
