"""Which address other devices are told: that of a real card, whatever else is on."""

import pytest

from kohakuterrarium.utils.network.cards.card import Card, choose_address
from kohakuterrarium.utils.network.cards.listed import listed_cards
from kohakuterrarium.utils.network.lan_address import is_own_address, lan_address

WIFI = Card("192.168.1.20", has_gateway=True, is_hardware=True)
CABLE = Card("10.0.0.5", has_gateway=True, is_hardware=True, metric=25)
NO_GATEWAY = Card("192.168.7.2", is_hardware=True)
SWITCH = Card("172.20.176.1")
BRIDGED = Card("192.168.1.30", has_gateway=True)
CLASH = Card("198.18.0.1", is_tunnel=True)
CLASH_AS_CARD = Card("198.18.0.1", has_gateway=True)
SING_BOX = Card("172.19.0.1", is_tunnel=True)
TAILSCALE = Card("100.101.5.6", is_tunnel=True)
OPENVPN = Card("10.8.0.6")
RENTED = Card("203.0.113.9", has_gateway=True, is_hardware=True)


@pytest.mark.parametrize(
    ("outwards", "cards", "told"),
    [
        pytest.param(WIFI, [CABLE, WIFI], WIFI, id="no tunnel"),
        pytest.param(CLASH, [CLASH, SWITCH, WIFI], WIFI, id="Clash"),
        pytest.param(CLASH_AS_CARD, [CLASH_AS_CARD, WIFI], WIFI, id="Clash as a card"),
        pytest.param(SING_BOX, [SING_BOX, SWITCH, WIFI], WIFI, id="sing-box"),
        pytest.param(TAILSCALE, [TAILSCALE, WIFI], WIFI, id="Tailscale"),
        pytest.param(OPENVPN, [OPENVPN, WIFI], WIFI, id="a VPN that looks like a card"),
        pytest.param(CLASH, [NO_GATEWAY, CLASH, WIFI], WIFI, id="the one with a way"),
        pytest.param(CLASH, [CABLE, WIFI, CLASH], WIFI, id="the default route"),
        pytest.param(BRIDGED, [BRIDGED, WIFI], BRIDGED, id="a bridge of this computer"),
        pytest.param(RENTED, [SWITCH, RENTED], RENTED, id="a rented server"),
        pytest.param(CLASH, [CLASH, SWITCH], None, id="Clash and no network"),
        pytest.param(TAILSCALE, [TAILSCALE], TAILSCALE, id="Tailscale alone"),
        pytest.param(WIFI, [], WIFI, id="the cards are not listed"),
        pytest.param(WIFI, [CABLE], WIFI, id="a second address of a card"),
    ],
)
def test_a_tunnel_is_never_told_while_there_is_a_real_card(outwards, cards, told):
    """Else the QR code points at an address no phone reaches."""
    assert choose_address(outwards.address, cards) == (told and told.address)


def test_the_cards_of_this_computer_are_read():
    """An answer of the system read wrongly gives addresses that are not here."""
    cards = listed_cards()
    assert all(is_own_address(card.address) for card in cards)
    told = lan_address()
    assert told is None or told in [card.address for card in cards]
