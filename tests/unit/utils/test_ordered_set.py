"""Unit tests for :mod:`kohakuterrarium.utils.ordered_set`."""

from kohakuterrarium.utils.ordered_set import OrderedSet


class TestOrderedSet:
    def test_keeps_the_order_of_first_addition(self):
        items = OrderedSet(["z", "a", "z"])
        items.add("m")
        items.add("a")
        items.update(["b", "z"])
        assert list(items) == ["z", "a", "m", "b"]

    def test_an_item_added_again_goes_to_the_end(self):
        items = OrderedSet(["z", "a"])
        items.discard("z")
        items.discard("missing")
        items.add("z")
        assert list(items) == ["a", "z"]

    def test_equals_a_set_with_the_same_items(self):
        assert OrderedSet("ba") == {"a", "b"} == OrderedSet("ab")
        assert OrderedSet("ba") != {"a"}

    def test_set_operations_with_builtin_sets(self):
        items = OrderedSet("cab")
        assert list(items - {"a"}) == ["c", "b"]
        assert {"x"} | items == {"x", "a", "b", "c"}
        assert frozenset(items).difference({"a"}) == {"b", "c"}

    def test_a_copy_is_independent(self):
        items = OrderedSet("ab")
        other = items.copy()
        other.add("c")
        assert list(items) == ["a", "b"]
        assert repr(other) == "OrderedSet(['a', 'b', 'c'])"
