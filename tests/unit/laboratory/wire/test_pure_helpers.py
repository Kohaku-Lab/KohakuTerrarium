"""The address book of the host, and its token."""

from kohakuterrarium.laboratory._internal.addressing import AddressDirectory
from kohakuterrarium.laboratory._internal.auth import TokenAuth

# ── AddressDirectory ─────────────────────────────────────────────


class TestAddressDirectory:

    def test_pick_listener_round_robin(self):
        d = AddressDirectory()
        d.register_listener("ch", "n1")
        d.register_listener("ch", "n2")
        # Sorted alphabetically; round-robin index increments.
        first = d.pick_listener("ch")
        second = d.pick_listener("ch")
        third = d.pick_listener("ch")
        # Pick rotates through n1, n2, n1.
        assert first == "n1"
        assert second == "n2"
        assert third == "n1"

    def test_evict_node(self):
        d = AddressDirectory()
        d.register_creature("c1", "n1")
        d.register_creature("c2", "n2")
        d.register_listener("ch1", "n1")
        d.register_listener("ch1", "n2")
        d.register_listener("ch2", "n1")
        c_removed, l_removed = d.evict_node("n1")
        assert c_removed == 1
        assert l_removed == 2
        # n2 still on ch1; ch2 removed entirely.
        assert d.listeners("ch1") == {"n2"}
        assert "ch2" not in d.known_channels()


# ── TokenAuth ─────────────────────────────────────────────────────


def test_only_an_empty_token_lets_everybody_in():
    secret, none = TokenAuth("secret"), TokenAuth("")
    assert secret.validate("secret") and none.validate("anything")
    assert none.validate(None) and not secret.validate(None)
